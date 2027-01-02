"""Audit offline 25 m shifts against the same optical observations in a private pilot."""
from collections import Counter, defaultdict
import json
from math import fsum
from pathlib import Path

from .projection_balance import balance
from . import (rooftop_direction, rooftop_first_sign, rooftop_landmarks, rooftop_projection,
               rooftop_reference, rooftop_score)
from .rooftop_manifest import (PrivateParser, camera_clock, fields, geometry, integer,
                               label, number, packets, receive, require)
from .rooftop_schedule import SECOND, inventory
from .rooftop_sources import load, screen_sources
from .rooftop_track import METRICS, assignments, validate_indices


CATEGORIES = ('neither_usable', 'control_only', 'forward_only', 'different_reports',
              'both_quiet', 'gain', 'loss', 'both_warned')
MATCHED = CATEGORIES[4:]


def decision(item, allowed, expected=None):
    fields(item, 'mask score' + (' frames' if expected is not None else ''))
    mask = integer(item['mask'])
    require(0 <= mask < 16 and (mask & allowed) == mask)
    if expected is not None:
        validate_indices(item['frames'], mask, expected)
    if mask.bit_count() < 2:
        require(item['score'] is None)
        return None
    score = number(item['score'])
    require(score >= 0)
    return score >= 5


def classify(window, allowed, expected=None):
    fields(window, 'control forward')
    control, forward = window['control'], window['forward']
    c, f = decision(control, allowed, expected), decision(forward, allowed, expected)
    if c is None:
        category = 'neither_usable' if f is None else 'forward_only'
    elif f is None:
        category = 'control_only'
    elif control['mask'] != forward['mask']:
        category = 'different_reports'
    else:
        category = MATCHED[2*int(c)+int(f)]
    return Counter({category: 1}, control_usable=int(c is not None), forward_usable=int(f is not None),
                   control_warnings=int(c is True), forward_warnings=int(f is True),
                   original_only_warned=int(c is True and f is None),
                   displaced_only_warned=int(f is True and c is None),
                   matched=int(category in MATCHED))


def evaluate(segment, encounter, times, frame_error, radio, issues, row, version, view=None, *, frozen=None):
    entry = encounter['entry_us']
    eligible = (not issues and encounter['link'] == 'independent' and segment['frozen'] is True
                and sum(entry <= t < entry+2*SECOND for t in times) >= 15)
    known, error, _ = radio
    reports = packets(encounter['updates'], evidence=Counter(), error=error)
    if version >= 2:
        indices = row['track_frames']
        if not times and segment['clock'] is not None:
            # A failed clock fit still leaves raw indices for the optical record.
            raw = segment['clock']['exposures_us']
            require(type(indices) is list and type(raw) is list)
            for prev, i in zip([-1]+indices, indices):
                require(prev < integer(i) < len(raw))
            indices = []
        counts, choices = assignments(entry, reports, times, frame_error, radio, indices, eligible)
    else:
        counts, slots = Counter(), []
        inventory(entry, reports, times if eligible else [], frame_error, error, known,
                  observe_slots=slots.extend)
        choices = [(sum(1 << j for j in range(4) if slots[i+j] == 'bounded_pair'), None, 0)
                   for i in (0, 4, 8)]
    for window, (mask, expected, stable) in zip(row['windows'], choices, strict=True):
        result = classify(window, mask, expected)
        if version >= 2 and result['matched'] and not (window['control']['mask'] & ~stable):
            counts['stable_matched_windows'] += 1
        counts.update(result)
    if version >= 3:
        derived = rooftop_projection.derive(row, view, counts, include_right=True) if version == 4 else None
        windows = []
        counts.update(rooftop_score.audit(row, entry, reports, error, segment['geometry'], choices,
                                          derived=derived, direction=rooftop_direction.window if version == 4 else None,
                                          observe_window=windows.append if version == 4 else None))
        if version == 4:
            gate = rooftop_first_sign.screen(encounter['link'], segment['frozen'], issues, eligible, counts)
            measurements = []
            counts.update(rooftop_first_sign.audit(
                view, row['positions'], windows, gate, counts,
                observe_measurement=measurements.append if frozen is not None else None))
            if frozen is not None:
                frozen.append(rooftop_reference.freeze(segment['split'], row, encounter, reports, measurements))
    return counts


def summarize(rows, radio_only):
    total = Counter()
    flights, sessions = defaultdict(list), defaultdict(list)
    for flight, session, counts in rows:
        total.update(counts)
        flights[flight].append(counts)
        sessions[session].append(counts)
    n = 3*len(rows)
    require(sum(total[k] for k in CATEGORIES) == n)
    require(sum(total[k] for k in MATCHED) == total['matched'])
    report = dict(optical_entries=len(rows), radio_only=radio_only, scheduled=n,
                  flights=len(flights), sessions=len(sessions),
                  by_matched_windows=[sum(c['matched'] == k for _, _, c in rows) for k in range(4)],
                  counts={k: total[k] for k in CATEGORIES + ('control_usable', 'forward_usable',
                                                           'control_warnings', 'forward_warnings', 'matched')})
    for metric in ('matched', 'gain', 'loss'):
        def equal(groups):
            return (100*fsum(sum(c[metric] for c in group)/(3*len(group))
                             for group in groups.values())/len(groups) if groups else None)
        report[metric+'_pct_scheduled'] = dict(pooled=100*total[metric]/n if n else None,
                                              equal_flight=equal(flights), equal_session=equal(sessions))
    quiet = total['gain']+total['both_quiet']
    report['gain_pct_matched_quiet'] = 100*total['gain']/quiet if quiet else None
    report['warning_balance'] = balance(
        original=total['control_warnings'], displaced=total['forward_warnings'],
        gain=total['gain'], loss=total['loss'], both=total['both_warned'], matched=total['matched'],
        original_only=total['control_only'], displaced_only=total['forward_only'],
        changed=total['different_reports'], original_only_warned=total['original_only_warned'],
        displaced_only_warned=total['displaced_only_warned'])
    return report


def compare(manifest, sources, outcomes, *, landmarks=None, references=None):
    private, info = screen_sources(manifest, sources)
    version = integer(outcomes['version'])
    fields(outcomes, 'version condition fixed_track_and_exposures entries' + (' cameras' if version == 4 else ''))
    require(version in (1, 2, 3, 4) and outcomes['condition'] == 'forward_25m'
            and outcomes['fixed_track_and_exposures'] is True and type(outcomes['entries']) is list)
    if version == 4:
        require(type(outcomes['cameras']) is dict and
                outcomes['cameras'].keys() == {s['recording'] for s in private['segments']})
    surveyed = defaultdict(Counter)
    if landmarks is not None:
        require(version == 4)
        records = rooftop_landmarks.register(landmarks, private['segments'])
    require(references is None or landmarks is not None)
    frozen = [] if references is not None else None
    extra = {1: '', 2: ' track_frames', 3: ' track_frames anchors_px projections_px',
             4: ' track_frames anchors_px positions'}
    index = {}
    for row in outcomes['entries']:
        fields(row, 'recording flight windows' + extra[version])
        key = label(row['recording']), label(row['flight'])
        require(key not in index and type(row['windows']) is list and len(row['windows']) == 3)
        index[key] = row

    rows, radio_only = defaultdict(list), Counter()
    for segment in private['segments']:
        split = segment['split']
        issues = set()
        geometry(segment['geometry'], issues)
        view = (rooftop_projection.camera(outcomes['cameras'][segment['recording']], segment['geometry'])
                if version == 4 else None)
        if landmarks is not None:
            surveyed[split].update(rooftop_landmarks.review(records[segment['recording']],
                                                           segment['geometry'], view))
        times, error = camera_clock(segment['clock'], issues, documented=True)
        radio = receive(segment['radio'], issues, documented=True)
        for e in segment['encounters']:
            if e['link'] == 'radio_only':
                radio_only[split] += 1
                continue
            row = index.pop((segment['recording'], e['flight']))
            counts = evaluate(segment, e, times, error, radio, issues, row, version, view, frozen=frozen)
            rows[split].append((e['flight'], segment['session'], counts))
    require(not index)
    coverage = info['screened']['by_split']
    if coverage is None:
        return dict(timing=info, paired=None)
    paired = {}
    for split, support in coverage.items():
        result = summarize(rows[split], radio_only[split])
        require(result['scheduled'] == support['scheduled_windows']
                and result['radio_only'] == support['radio_only']
                and result['counts']['matched'] <= support['bounded']['windows'])
        if version >= 2:
            track = {k: sum(c[k] for _, _, c in rows[split]) for k in METRICS}
            require(track['stable_matched_windows'] <= result['counts']['matched']
                    <= track['eligible_windows'] <= track['recorded_windows'] <= support['bounded']['windows'])
            require(track['eligible_pairs'] + track['recorded_only_pairs'] == track['recorded_pairs'])
            result['track_support'] = track
        if version >= 3:
            scores = {k: sum(c[k] for _, _, c in rows[split]) for k in rooftop_score.METRICS}
            for arm in rooftop_score.ARMS:
                require(scores[arm+'_scores'] == result['counts'][arm+'_usable'])
                require(scores['shared_pairs'] <= scores[arm+'_pairs'] <= track['eligible_pairs'])
            result['score_support'] = scores
            if version == 4:
                result['projection_support'] = rooftop_projection.support(rows[split], scores,
                                                                         track['eligible_pairs'])
                result['landmark_check'] = dict(surveyed[split]) if landmarks is not None else None
                result['direction'] = rooftop_direction.summarize(
                    rows[split], result['counts'], track['eligible_pairs'], result['projection_support'])
                result['first_sign'] = rooftop_first_sign.summarize(rows[split])
        paired[split] = result
    if frozen is not None:
        # Do not open the private reference file until all streams and splits have been scored.
        document = load(references) if isinstance(references, Path) else references
        accuracy = rooftop_reference.review(document, frozen, paired)
        for split, result in paired.items():
            result['reference_accuracy'] = accuracy[split]
    return dict(timing=info, paired=paired)


def main(argv=None):
    parser = PrivateParser(description=__doc__)
    for name in ('manifest', 'register', 'outcomes'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--landmarks', type=Path, help='Check a survey against the version 4 camera.')
    parser.add_argument('--references', type=Path,
                        help='Review fixed first warnings using independent positions. Requires --landmarks.')
    args = parser.parse_args(argv)
    try:
        survey = None
        if args.landmarks is not None:
            survey = load(args.landmarks)
            require(type(survey) is dict)
        answer = compare(load(args.manifest), load(args.register), load(args.outcomes),
                         landmarks=survey, references=args.references)
        text = json.dumps(answer, indent=2, sort_keys=True, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print('Invalid comparison. Check local records, geometry, frame indices, report membership, scores and references.')
        return 1
    print(text)
    info = answer['timing']
    return 0 if not info['withheld'] and info['screened']['manifest']['complete_for_review'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
