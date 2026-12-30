"""Audit private field manifests without reading media or emitting identifiers."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from math import ceil, hypot, isfinite
from pathlib import Path

from .align_exposures import align
from .rooftop_schedule import SECOND, Packet, distinct, inventory


def require(test):
    if not test:
        raise ValueError('invalid field manifest')


def fields(item, names):
    require(type(item) is dict and item.keys() == set(names.split()))


def label(s):
    require(type(s) is str and s and s == s.strip())
    return s


def integer(x):
    require(type(x) is int)
    return x


def allowance(x):
    require(integer(x) >= 0)
    return x


def number(x):
    require(type(x) in (float, int) and isfinite(x))
    return x


def span(pair):
    require(type(pair) is list and len(pair) == 2)
    lo, hi = map(integer, pair)
    require(lo <= hi)
    return lo, hi


def geometry(g, issues):
    if g is None:
        issues.add('missing_geometry')
        return
    fields(g, 'basis focal_px fit before after')
    if g['basis'] != 'surveyed_rectified':
        issues.add('geometry_basis')
    focal = number(g['focal_px'])
    require(focal > 0 and type(g['fit']) is list)
    fit = set(map(label, g['fit']))
    if len(fit) < 3 or len(fit) != len(g['fit']):
        issues.add('fit_landmarks')
    held = []
    for phase in ('before', 'after'):
        zones = {}
        require(type(g[phase]) is list)
        for point in g[phase]:
            fields(point, 'key zone residual_px')
            key = label(point['key'])
            zone = point['zone']
            require(zone in ('center', 'edge'))
            if key in fit or key in zones:
                issues.add('landmark_reuse')
            zones[key] = zone
            residual = point['residual_px']
            if residual is None:
                issues.add('unseen_landmark')
            else:
                require(type(residual) is list and len(residual) == 2)
                if 1000*hypot(*map(number, residual)) > focal:
                    issues.add('landmark_budget')
        if set(zones.values()) != {'center', 'edge'}:
            issues.add('landmark_coverage')
        held.append(zones)
    if held[0] != held[1]:
        issues.add('changed_landmarks')


def camera_clock(c, issues):
    if c is None:
        issues.add('missing_camera_clock')
        return [], None
    fields(c, 'basis exposures_us fit_us check_us jitter_us row_error_us')
    if c['basis'] != 'independent_exposure_midpoint':
        issues.add('camera_clock_basis')
        return [], None
    require(all(type(c[k]) is list for k in ('exposures_us', 'fit_us', 'check_us')))
    if (len(c['exposures_us']) < 2 or not 2 <= len(c['fit_us']) <= 64
            or len(c['check_us']) < 2 or c['row_error_us'] is None or c['jitter_us'] is None):
        issues.add('incomplete_clock')
        return [], None
    jitter = allowance(c['jitter_us']) + allowance(c['row_error_us'])
    def seconds(x):
        return Fraction(integer(x), SECOND)
    raw = list(map(seconds, c['exposures_us']))
    require(all(a < b for a, b in zip(raw, raw[1:])))
    marks = []
    for k in ('fit_us', 'check_us'):
        group = []
        for mark in c[k]:
            require(type(mark) is list and len(mark) == 3)
            x, lo, hi = map(seconds, mark)
            require(lo <= hi)
            group.append((x, lo, hi))
        marks.append(sorted(group))
    if len({x for group in marks for x, _, _ in group}) != sum(map(len, marks)):
        issues.add('timing_mark_reuse')
        return [], None
    try:
        times, result = align(raw, *marks, Fraction(jitter, 1000), Fraction(25))
    except ValueError:
        issues.add('invalid_clock_fit')
        return [], None
    # Account for the final conversion to integer microseconds as well.
    exact = [Fraction(t)*SECOND for t in times]
    rounded = list(map(round, exact))
    require(all(a < b for a, b in zip(rounded, rounded[1:])))
    rounding = max(abs(a - b) for a, b in zip(rounded, exact))
    error = ceil(result['absolute_bound_ms']*1000 + float(rounding))
    if not all(check['inside'] for check in result['checks']):
        issues.add('failed_clock_check')
    if error > 25000 or result['change_bound_ms']*1000 + 2*float(rounding) > 25000:
        issues.add('camera_time_budget')
    return rounded, error


def receive(r, issues):
    fields(r, 'source height state_basis receipt_error_us coverage_us')
    if r['source'] not in ('local_receiver', 'documented_archive'):
        issues.add('unknown_source')
    if r['height'] != 'common_datum':
        issues.add('height_basis')
    known = r['state_basis'] in ('measurement', 'bounded_epoch')
    if not known:
        issues.add('report_time_basis')
    error = r['receipt_error_us']
    if error is None:
        issues.add('receipt_time_budget')
    else:
        allowance(error)
    require(type(r['coverage_us']) is list)
    intervals = list(map(span, r['coverage_us']))
    require(all(a[1] < b[0] for a, b in zip(intervals, intervals[1:])))
    return known, error, intervals


def packets(rows):
    require(type(rows) is list)
    items = []
    for row in rows:
        fields(row, 'key receipt_us state_us')
        state = None if row['state_us'] is None else span(row['state_us'])
        items.append(Packet(label(row['key']), integer(row['receipt_us']), state))
    return items


def encounter(e, times, frame_error, radio, issues, counts):
    fields(e, 'flight aircraft link entry_us updates')
    known, error, intervals = radio
    link = e['link']
    require(link in ('independent', 'ambiguous', 'unlinked', 'radio_only'))
    reports = packets(e['updates'])
    require(all(any(a <= p.receipt <= b for a, b in intervals) for p in reports))
    if link == 'radio_only':
        require(e['entry_us'] is None and reports)
        distinct(reports)
        counts['radio_only'] += 1
        return
    entry = integer(e['entry_us'])
    counts['optical_encounters'] += 1
    if link != 'independent':
        issues.add('unresolved_link')
    stop = entry + 15*SECOND
    if not times or times[0] > entry or times[-1] < stop:
        issues.add('short_video')
    if sum(entry <= t < entry + 2*SECOND for t in times) < 15:
        issues.add('short_prefix')
    if not any(a <= entry and b >= stop for a, b in intervals):
        issues.add('receiver_gap')
    result = inventory(entry, reports, times, frame_error, error, known)
    counts.update(result)
    if result['bounded_pair'] != 12:
        issues.add('incomplete_or_sensitive_slots')
    return result


def audit(manifest, *, observe=None):
    """Optionally collect private per-encounter counts in memory during the same pass."""
    fields(manifest, 'version segments')
    require(integer(manifest['version']) == 1)
    require(type(manifest['segments']) is list and manifest['segments'])
    groups = {k: {} for k in ('session', 'flight', 'aircraft')}
    totals, failures = Counter(), Counter()
    seen = set()
    overlaps = set()
    def assign(kind, value, split):
        if groups[kind].setdefault(label(value), split) != split:
            overlaps.add(kind)
    for s in manifest['segments']:
        fields(s, 'session recording split frozen geometry clock radio encounters')
        split = s['split']
        require(split in ('calibration', 'development', 'evaluation'))
        assign('session', s['session'], split)
        recording = label(s['recording'])
        require(recording not in seen)
        seen.add(recording)
        issues = set()
        if s['frozen'] is not True:
            issues.add('protocol_unfrozen')
        geometry(s['geometry'], issues)
        times, frame_error = camera_clock(s['clock'], issues)
        radio = receive(s['radio'], issues)
        require(type(s['encounters']) is list)
        if not s['encounters']:
            issues.add('no_encounters')
        flights = set()
        for e in s['encounters']:
            assign('flight', e['flight'], split)
            require(e['flight'] not in flights)
            flights.add(e['flight'])
            if e['aircraft'] is not None:
                assign('aircraft', e['aircraft'], split)
            else:
                totals['unknown_aircraft'] += 1
            result = encounter(e, times, frame_error, radio, issues, totals)
            if observe is not None:
                observe(s, e, result)
        failures.update(issues)
    require(totals['windows'] == 3*totals['optical_encounters'])
    complete = bool(totals['optical_encounters']) and not failures and not overlaps
    return dict(complete_for_review=complete, recordings=len(seen),
                groups={k: len(v) for k, v in groups.items()},
                split_conflicts=sorted(overlaps), segments_with_issue=dict(failures),
                counts={**dict.fromkeys(('optical_encounters', 'radio_only', 'windows',
                                        'nominal_windows', 'bounded_windows'), 0), **totals})


def unique_pairs(items):
    result = dict(items)
    require(len(items) == len(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    try:
        with args.manifest.open(encoding='utf-8-sig') as source:
            result = audit(json.load(source, object_pairs_hook=unique_pairs))
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print('Invalid or unreadable manifest. Verify the schema, ordering and units locally.')
        return 1
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0 if result['complete_for_review'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
