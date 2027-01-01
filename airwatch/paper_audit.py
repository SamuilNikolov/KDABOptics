"""Check the published single-camera comparisons without any private archives or packages."""
import argparse
import csv
from itertools import product
import json
import math
from pathlib import Path
from statistics import median

from . import projection_figure, projection_onset_figure, projection_support_figure

METRICS = Path(__file__).resolve().parents[1]/'docs/metrics'
PROFILES = ('guarded', 'bundled')
CLOCKS = ('shared', 'receipt', 'nominal', 'late100')
RULES = ('fixed', 'train99')
CHOICES = ('original', 'motion')
AXES = ('along', 'right')
SIZES = (5, 10, 15, 20, 25, 40, 60, 100)
CONTROL = ('control', 0)
ARMS = (CONTROL,)+tuple((a, m*s) for a, m, s in product(AXES, SIZES, (-1, 1)))
CHANGES = (('control', *CONTROL),)+tuple(product(('step', 'ramp'), AXES, (-60, -25, 25, 60)))
REPORTS = ('empty', 'short', 'ambiguous', 'lost_report', 'no_clock', 'before_lock',
           'no_exposure', 'no_track', 'outside_image', 'usable')
N = 55*96*3
HISTORIES = 55*96


def check(ok, *context):
    if not ok:
        raise ValueError('inconsistent evidence at '+str(context))


def close(a, b):
    return math.isclose(a, b, abs_tol=1.e-10, rel_tol=0.)


def number(value):
    if value == '':
        return None
    if value.isdecimal():
        return int(value)
    x = float(value)
    check(math.isfinite(x) and x >= 0, 'nonfinite or negative number', value)
    return x


def load(root, name, extra=(), arms=ARMS):
    dims = ('profile', 'clock', *(k for k, _ in extra))
    expected = {(*parts, *arm) for parts in product(PROFILES, CLOCKS, *(values for _, values in extra))
                for arm in arms}
    names = (*dims, 'shape', 'axis', 'shift_m') if arms == CHANGES else (*dims, 'axis', 'shift_m')
    data = {}
    with (root/(name+'.csv')).open(newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        check(len(header) == len(set(header)) and set(names) <= set(header), name, 'columns')
        for r in reader:
            check(None not in r and None not in r.values(), name, reader.line_num)
            key = (*(r[k] for k in names[:-1]), int(r['shift_m']))
            check(key in expected and key not in data, name, key)
            data[key] = {k: number(v) for k, v in r.items() if k not in names}
    check(data.keys() == expected, name, 'incomplete grid')
    return data


def support(base, r, s, key):
    check((r['recordings'], r['passages'], r['locks'], r['windows']) == (55, 9, 40, N), key, 'design')
    check(0 <= r['matched'] <= min(r['usable'], base['usable']) <= N and r['warnings'] <= r['usable'] <= N,
          key, 'available')
    check(r['matched_warnings']-r['matched_control'] == r['gained_alerts']-r['lost_alerts']
          and r['gained_alerts'] <= r['matched_warnings'] <= r['matched']
          and r['lost_alerts'] <= r['matched_control'] <= min(r['matched'], base['warnings'])
          and r['gained_alerts']+r['matched_control'] <= r['matched'], key, 'paired difference')
    check(s['reports'] == 4*N and s['scheduled'] == N, key, 'scheduled')
    for prefix, total in [('window_', N), ('report_', 4*N)]:
        check(sum(s[prefix+k] for k in REPORTS) == total, key, prefix)
    check(s['window_usable'] == r['usable'] == s['recovered']+s['changed_mask']+s['same_mask']
          and base['usable'] == s['lost']+s['changed_mask']+s['same_mask']
          and s['same_mask'] == r['matched'], key, 'support transitions')
    check(r['warnings'] == s['warnings'] == s['same_warnings']+s['changed_warnings']+s['recovered_warnings']
          and s['new_warnings'] == r['gained_alerts']
          and r['matched_warnings'] == s['same_warnings'] == s['continued']+s['new_warnings']
          and r['matched_control'] == s['continued']+r['lost_alerts']
          and s['changed_warnings'] <= s['changed_mask'] and s['recovered_warnings'] <= s['recovered'],
          key, 'warning transitions')


def thresholds(r, s, t, peer, motion, key):
    check(t['recordings'] == 55 and t['passages'] == 9 and t['scheduled'] == motion['scheduled'] == N
          and t['available'] == r['usable'] and t['paired'] == r['matched']
          and t['suspect_warnings'] <= min(t['suspect'], t['warnings'])
          and max(t['suspect'], t['warnings']) <= t['available'], key, 'cutoffs')
    if key[2] == 'fixed':
        check(t['warnings'] == r['warnings'] and t['gained'] == r['gained_alerts']
              and t['cleared'] == r['lost_alerts'], key, 'fixed rule')
    check(t['same_reports'] == peer['same_reports'] and t['own_only_warning'] == peer['other_only_warning']
          and t['own_only_warning']+t['other_only_warning'] <= t['same_reports'], key, 'profile pairs')
    check(close(t['balanced_coverage'], s['balanced_coverage'])
          and close(t['balanced_coverage']*t['balanced_response'], t['balanced_yield']), key, 'balanced')
    for k in ('coverage', 'response', 'yield'):
        check(0 <= t['omit_low_'+k] <= t['balanced_'+k]+1.e-12
              and t['balanced_'+k] <= t['omit_high_'+k]+1.e-12 <= 1.+1.e-12, key, 'omission', k)
    check(motion['retained']+motion['brief']+motion['weak'] == r['locks'], key, 'track count')
    for k, other in [('available', 'available'), ('warnings', 'warnings'), ('paired', 'paired'),
                     ('gained', 'gained'), ('cleared', 'cleared'), ('concerns', 'suspect'),
                     ('flagged', 'suspect_warnings')]:
        check(motion['motion_'+k] <= motion['original_'+k] == t[other], key, 'screen', k)
    for mode in CHOICES:
        check(motion[mode+'_largest'] <= motion[mode+'_flagged'] <= motion[mode+'_warnings']
              and (motion[mode+'_exposures'] is None) == (key[-1] != 0), key, mode, 'concentration')


def limits(table):
    for p, c, rule, axis, sign in product(PROFILES, CLOCKS, RULES, AXES, (-1, 1)):
        rows = [table[p, c, rule, axis, sign*m] for m in SIZES]
        control = table[p, c, rule, *CONTROL]
        for weighting in ('pooled', 'balanced'):
            check(control[weighting+'_min_m'] is None, p, c, rule, 'limit on unshifted control')
            def rates(x):
                if weighting == 'pooled':
                    return x['available']/N, x['warnings']/x['available']
                return x['balanced_coverage'], x['balanced_response']
            answer = None
            if rates(control)[1] <= .05:
                for size, r in reversed(list(zip(SIZES, rows))):
                    coverage, response = rates(r)
                    if coverage < 2./3. or response < .90:
                        break
                    answer = size
            check(all(r[weighting+'_min_m'] == answer for r in rows), p, c, rule, axis, sign, weighting)


def refit(r, prior, motion, summary, key):
    profile, _, train, test, _, _ = key
    check(r['scheduled'] == N == r['screened_out']+r['no_score']+r['no_calibration']+r['available']
          and r['common'] == r['available'] == prior['available'] == motion[test+'_available']
          and r['paired'] == motion[test+'_paired'] and r['warnings'] <= r['available'], key, 'support')
    check(r['warnings']-prior['warnings'] == r['refit_added']-r['refit_removed']
          and r['refit_added'] <= r['warnings'] and r['refit_removed'] <= prior['warnings'], key, 'refit')
    if train == 'original':
        check(all(r[k] == motion[test+'_'+k] for k in ('warnings', 'gained', 'cleared'))
              and r['refit_added'] == r['refit_removed'] == 0, key, 'baseline')
    check(close(r['coverage'], r['available']/N) and close(r['yield'], r['warnings']/N)
          and close(r['response'], r['warnings']/r['available'])
          and close(r['balanced_coverage']*r['balanced_response'], r['balanced_yield'])
          and close(r['balanced_coverage'], prior['balanced_coverage']), key, 'rates')
    # One training recording contributes to the four folds that hold out other seeds.
    n = 40 if train == 'original' else motion['retained']
    check(r['valid_omissions'] == r['omissions'] == 4*n and r['fits'] == 5
          and r['cut_low'] <= r['cut_median'] <= r['cut_high'] and r['median_move'] <= r['max_move'],
          key, 'deletions')
    info = tuple(r[k] for k in ('cut_low', 'cut_median', 'cut_high', 'omissions', 'median_move', 'max_move'))
    check(summary.setdefault((profile, train), info) == info, key, 'changed fit')


def onset(r, base, key):
    check(r['scheduled'] == HISTORIES == r['no_baseline']+r['already_warning']+r['quiet']
          and all(r[k] == base[k] for k in ('no_baseline', 'already_warning', 'quiet')), key, 'opening')
    check(r['quiet'] == r['no_update']+r['followed'] and r['followed_to_end'] <= r['followed']
          and r['followed'] == r['quiet_at_end']+r['warned']
          and r['warned'] == r['control_warning']+r['changed_mask']+r['incremental'], key, 'first outcomes')
    check(key[-1] != 0 or r['control_warning'] == r['warned'], key, 'control alerted before itself')
    for series, field in [('warned', 'warning_median_s'), ('incremental', 'incremental_median_s')]:
        times = []
        for j in range(1, 9):
            count = r[f'{series}_{j}s']
            check(len(times) <= count <= r[f'warned_{j}s'] <= r['warned'], key, series, j)
            times.extend([j]*(count-len(times)))
        check(len(times) == r[series] and (median(times) if times else None) == r[field], key, field)
    rates = [r[f'balanced_{j}s'] for j in range(1, 9)]
    check(0 <= min(rates) <= max(rates) <= 1 and rates == sorted(rates), key, 'cumulative')
    size = r['incremental_median_abs_m']
    check((size is None) == (r['incremental'] == 0) and (size is None or size <= abs(key[-1])),
          key, 'triggering magnitude')


def geometry(root, raw):
    """Check all seven marginal tables against the same issued decisions."""
    edges = dict(ideal_scaled=(2.5, 5, 10, 20), acute_deg=(5, 15, 30, 60),
                 range_m=(1000, 2000, 3000), px_per_m=(5, 10, 15))
    factors = dict(fov=('5', '6', '7', '8', '9'), cohort=('original', 'new'),
                   sky=('high-noon', 'backlight', 'cold-front', 'three-decks', 'sunset'))
    for field, breaks in edges.items():
        factors[field] = tuple(f'[{a},{b})' for a, b in zip((0, *breaks), (*breaks, 'inf')))
    levels = tuple((k, v) for k, labels in factors.items() for v in labels)
    grid = {}
    with (root/'projection_geometry.csv').open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            key = row['profile'], row['axis'], int(row['shift_m']), row['factor'], row['level']
            check(key not in grid and None not in row and None not in row.values(), key, 'geometry row')
            grid[key] = {k: number(v) for k, v in row.items() if k not in ('profile', 'axis', 'shift_m', 'factor', 'level')}
    bounds = {}
    for p, axis, m in product(PROFILES, AXES, (-100, -60, -25, 25, 60, 100)):
        base = raw[p, 'shared', *CONTROL]
        prior = raw[p, 'shared', axis, m]
        targets = dict(scheduled=N, nominal=base['usable'], usable=prior['usable'],
                       false_warnings=base['warnings'], warnings=prior['warnings'], paired=prior['matched'],
                       gained=prior['gained_alerts'], cleared=prior['lost_alerts'],
                       quiet_pairs=prior['matched']-prior['matched_control'])
        for factor, labels in factors.items():
            totals = dict.fromkeys(targets, 0)
            for level in labels:
                key = p, axis, m, factor, level
                r = grid[key]
                check(r['scheduled'] == r['reference_windows']*96
                      and r['nominal'] == r['paired']+r['changed']+r['lost']
                      and r['usable'] == r['paired']+r['changed']+r['recovered']
                      and r['gained'] <= r['quiet_pairs'] <= r['paired']
                      and r['paired_passages'] <= r['passages'] <= r['recordings']
                      and r['sparse'] == (r['passages'] < 3)
                      and r['paired_sparse'] == (r['paired_passages'] < 3), key, 'geometry support')
                for k, target in [('new_per_scheduled', 'scheduled'), ('new_per_quiet_pair', 'quiet_pairs')]:
                    check(r[k] == (r['gained']/r[target] if r[target] else None), key, k)
                for k in ('range_m', 'acute_deg', 'ideal_scaled'):
                    x = r['arm_min_'+k], r['arm_max_'+k]
                    check(x[0] <= x[1] and bounds.setdefault((axis, m, k), x) == x, key, k)
                for k in totals:
                    totals[k] += r[k]
            check(totals == targets, p, axis, m, factor, 'marginal totals')
    check(len(grid) == 24*len(levels), 'geometry grid')
    return grid


def supplemental(root, name, keys, expected, fields=None, *, rates=False, fractions=()):
    records = {}
    with (root/(name+'.csv')).open(newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        check(len(header) == len(set(header)) and set(keys) <= set(header), name, 'columns')
        for r in reader:
            check(None not in r and None not in r.values(), name, reader.line_num)
            key = tuple(r[k] for k in keys)
            check(key in expected and key not in records, name, key)
            use = fields if fields is not None else (k for k in r if k not in keys)
            values = {k: number(r[k]) for k in use}
            for k, v in values.items():
                if k in fractions:
                    check(v is None or 0 <= v <= 1, name, key, k)
                elif rates and k.endswith(('_pct', '_pp')):
                    check(v is not None and 0 <= v <= 100, name, key, k)
                elif k not in ('max_label_error_px', 'median_gap_s', 'max_gap_s', 'max_abs_px'):
                    check(type(v) is int, name, key, k)
            records[key] = values
    check(records.keys() == expected, name, 'incomplete grid')
    return records


def provenance(root, raw):
    phases = supplemental(root, 'training_phase', ('group',), {('all',), ('overlap',), ('no_overlap',)})
    training = phases['all',]
    check(training == phases['overlap',] and training['passages'] == 9
          and training['recordings'] == 55 and training['configs'] == 11, 'reused motion')
    check((training['training_clips'], training['training_frames']) == (50, 4860)
          and training['max_label_error_px'] <= .001
          and training['passages'] <= training['overlapping_clips'] <= training['training_clips']
          and training['overlapping_clips'] <= training['overlapping_frames'] <= training['training_frames']
          and 0 <= training['within_50ms'] <= training['within_100ms'] <= training['ticks'] == 131*9
          and 0 <= training['median_gap_s'] <= training['max_gap_s'], 'training membership')
    for k, v in phases['no_overlap',].items():
        if k in ('training_clips', 'training_frames', 'max_label_error_px'):
            check(v == training[k], 'training inventory', k)
        elif k in ('median_gap_s', 'max_gap_s'):
            check(v is None, 'empty phase gaps', k)
        else:
            check(v == 0, 'empty phase count', k)
    replay = supplemental(root, 'single_replay', ('profile',), {(p,) for p in PROFILES})
    for key, r in replay.items():
        check(r['scheduled_frames'] == r['recordings']*480 == 26400
              and r['common'] == r['exact'] == 26247 and r['archived'] == r['shared']
              and r['max_abs_px'] == r['label_changes'] == r['removed'] == r['added'] == 0,
              key, 'optical replay')
        check(r['common_locks'] == raw[key[0], 'shared', *CONTROL]['locks']
              and r['common_points'] <= r['archived']
              and r['common_points_b_failed'] <= min(r['b_failed'], r['common_points'])
              and r['full_points'] == r['common_points']-r['lost_points']+r['gained_points']
              and r['changed_anchors'] <= r['changed_observations'] <= r['common_points']-r['lost_points']
              and abs(r['common_locks']-r['full_locks']) <= r['lock_status_changes'] <= r['extra_recordings']
              and max(r['lock_id_changes'], r['prefix_count_changes']) <= r['extra_recordings']
              and max(r['packet_slots_changed'], r['packet_reasons_changed']) <= 96*12*r['extra_recordings'],
              key, 'optical selections')
        check(r['left_n']+r['right_n']-r['common'] <= r['scheduled_frames']
              and r['common'] <= min(r['left_n'], r['right_n'])
              and 0 < r['extra_recordings'] <= r['left_n']-r['common'], key, 'slot intersection')
    for k in ('extra_recordings', 'left_n', 'right_n', 'b_failed'):
        check(replay['guarded',][k] == replay['bundled',][k], 'shared exposures', k)
    arms = [arm for arm in ARMS if abs(arm[1]) in (0, 25)]
    schedule = supplemental(root, 'single_schedule', ('profile', 'group', 'axis', 'shift_m'),
                            {(p, g, a, str(m)) for p, g, (a, m) in product(PROFILES, ('all', 'additional'), arms)})
    for key, r in schedule.items():
        p, group, axis, m = key
        n = 55 if group == 'all' else replay[p,]['extra_recordings']
        check(r['recordings'] == n and r['scheduled'] == n*96*3, key, 'schedule')
        same, both = r['same_report_mask'], r['both_usable']
        check(r['common_usable'] == both+r['support_lost'] and r['full_usable'] == both+r['support_gained']
              and both+r['support_lost']+r['support_gained'] <= r['scheduled']
              and r['common_warnings'] <= r['common_usable'] and r['full_warnings'] <= r['full_usable']
              and r['warnings_lost_with_support'] <= r['support_lost']
              and r['warnings_gained_with_support'] <= r['support_gained'], key, 'schedule support')
        old = r['cleared_same_mask']+r['cleared_changed_mask']+r['warnings_lost_with_support']
        new = r['added_same_mask']+r['added_changed_mask']+r['warnings_gained_with_support']
        check(r['added_same_mask']+r['cleared_same_mask'] <= r['changed_score'] <= same <= both
              and r['added_changed_mask']+r['cleared_changed_mask'] <= both-same
              and 0 <= r['common_warnings']-old == r['full_warnings']-new <= both, key, 'schedule transitions')
        if group == 'all':
            base = raw[p, 'shared', axis, int(m)]
            subset = schedule[p, 'additional', axis, m]
            check(r['common_usable'] == base['usable'] and r['common_warnings'] == base['warnings'],
                  key, 'primary projection')
            for k, v in r.items():
                if k in ('recordings', 'scheduled', 'common_usable', 'full_usable', 'common_warnings',
                         'full_warnings', 'both_usable', 'same_report_mask'):
                    check(v >= subset[k], key, 'subset', k)
                else:
                    check(v == subset[k], key, 'unchanged recordings', k)
    return training, replay, schedule


def encounters(root, raw):
    """Reconstruct the encounter distribution independently of the interval comparison."""
    keys = ('profile', 'clock', 'axis', 'shift_m')
    expected = {(p, c, a, str(m)) for p, c, a, m in raw}
    cells = {(i, j): f'seen{i}_warn{j}' for i in range(4) for j in range(i+1)}
    blocks = dict(usable='usable', warned='warnings', matched='matched', matched_control='matched_control',
                  matched_warned='matched_warnings', new='gained_alerts', cleared='lost_alerts')
    fields = (*cells.values(), *('blocks_'+k for k in blocks), 'scheduled', 'unobserved', 'incomplete',
              'complete', 'complete_warning', 'incomplete_warning', 'any_warning', 'matched_none',
              'matched_partial', 'matched_full', 'full_new', 'full_quiet_control', 'full_quiet',
              'full_cleared', 'full_both', 'any_new_block', 'new_with_control', 'matched_new',
              'partial_new_no_control', 'new_with_unmatched_control')
    table = supplemental(root, 'projection_encounter', keys, expected, fields)
    for k, r in table.items():
        z = raw[*k[:3], int(k[-1])]
        check(all(r['blocks_'+x] == z[y] for x, y in blocks.items()), k, 'encounter windows')
        counts = {(i, j): r[v] for (i, j), v in cells.items()}
        check(sum(counts.values()) == HISTORIES == r['scheduled']
              and sum(i*n for (i, j), n in counts.items()) == z['usable']
              and sum(j*n for (i, j), n in counts.items()) == z['warnings'], k, 'count from blocks')
        check(r['unobserved'] == counts[0, 0] and r['complete'] == sum(counts[3, j] for j in range(4))
              and r['complete_warning'] == r['complete']-counts[3, 0]
              and r['complete']+r['incomplete']+r['unobserved'] == HISTORIES
              and r['any_warning'] == sum(n for (_, j), n in counts.items() if j)
              and r['any_warning'] == r['complete_warning']+r['incomplete_warning'], k, 'encounter support')
        check(r['matched_none']+r['matched_partial']+r['matched_full'] == HISTORIES
              and r['full_quiet']+r['full_new'] == r['full_quiet_control']
              and r['full_quiet_control']+r['full_both']+r['full_cleared'] == r['matched_full'] <= r['complete']
              and r['full_both']+r['full_new'] <= r['complete_warning']
              and r['any_new_block'] == r['new_with_control']+r['matched_new'] <= z['gained_alerts']
              and r['matched_new'] == r['full_new']+r['partial_new_no_control']+r['new_with_unmatched_control'],
              k, 'paired encounters')
    return table


def sensitivity_rates(r, stable, lost, key):
    for name, count in (('stable', stable), ('lost', lost)):
        def val(s):
            return r[name+'_'+s]
        check(val('pooled_pct') == round(100.*count/r['scheduled'], 6)
              and val('passages') == 9 == val('higher')+val('tied') and val('lower') == 0,
              key, name, 'scheduled rate')
        for u in ('passage', 'seed'):
            check(val('omit_'+u+'_low_pp') <= val('equal_pp') <= val('omit_'+u+'_high_pp'),
                  key, name, u, 'omissions')


def intervals(root, raw, timing):
    """Check zero offset, nested timing intervals and deadlines on the same scheduled histories."""
    base = encounters(root, raw)
    clocks, starts, units = ('shared', 'late100'), ('-25', '-125'), ('window', 'encounter')
    arms = [(a, str(m)) for a, m in ARMS if abs(m) in (0, 25)]
    fixed_keys = {(*pc, *arm, u, s) for pc in product(PROFILES, clocks) for arm, u, s in product(arms, units, starts)}
    fixed = supplemental(root, 'projection_interval', ('profile', 'clock', 'axis', 'shift_m', 'unit', 'start_ms'),
                         fixed_keys, rates=True)
    for k, r in fixed.items():
        m, unit = k[3:5]
        b = base[k[:4]]
        window = unit == 'window'
        n = N if unit == 'window' else HISTORIES
        chk = b['blocks_matched'] if window else b['matched_full']
        control = m == '0'
        if window:
            eligible = chk if control else chk-b['blocks_matched_control']
            nominal = b['blocks_warned' if control else 'blocks_new']
        else:
            eligible = chk if control else b['full_quiet_control']
            nominal = b['complete_warning' if control else 'full_new']
        check(r['scheduled'] == n and r['end_ms'] == 25 and r['nominal_support'] == chk
              and r['nominal_eligible'] == eligible and r['nominal'] == nominal, k, 'nominal offset')
        ref = fixed[*k[:-1], '-25']
        check(r['persistent'] <= ref['persistent'] <= nominal == ref['nominal'] <= ref['possible'] <= r['possible']
              and r['possible'] <= r['supported_any'] <= n
              and r['persistent'] <= r['eligible_all'] <= r['supported_all'] <= chk
              and r['persistent'] == r['same_window']+r['moving_window']
              and (not window or not r['moving_window']), k, 'interval bounds')
        check(nominal == r['persistent']+r['lost_support']+r['lost_control']+r['lost_warning']
              and r['possible'] == nominal+r['gained']
              and r['three_all'] == r['persistent']+r['three_false'] <= nominal <= r['three_any']
              and r['three_any']+r['three_missed'] == r['possible'], k, 'interval events')
        sensitivity_rates(r, r['persistent'], nominal-r['persistent'], k)
    arms = [(s, a, str(m)) for s, a, m in CHANGES if m in (0, 25)]
    grid = {(*pc, *arm, s, h) for pc in product(PROFILES, clocks)
            for arm, s, h in product(arms, starts, ('4', '8'))}
    roll = supplemental(root, 'projection_onset_interval',
                        ('profile', 'clock', 'shape', 'axis', 'shift_m', 'start_ms', 'deadline_s'), grid, rates=True)
    for k, r in roll.items():
        p, c, shape, axis, m, start, h = k
        b = timing[p, c, 'fixed', shape, axis, int(m)]
        term = 'warned' if m == '0' else 'incremental'
        check(r['scheduled'] == HISTORIES and r['end_ms'] == 25 and r['quiet_zero'] == b['quiet']
              and (h != '8' or r['follow_zero'] == b['followed'])
              and r['raw_zero'] == b[f'warned_{h}s'] and r['event_zero'] == b[f'{term}_{h}s'], k, 'onset at zero')
        ref, late = roll[*k[:5], '-25', h], roll[*k[:-1], '8']
        fields = ('quiet', 'follow', 'raw', 'event')
        for x in fields:
            check(r[x+'_all'] <= ref[x+'_all'] <= ref[x+'_zero'] == r[x+'_zero'] <= ref[x+'_any'] <= r[x+'_any'],
                  k, 'timing bounds', x)
        for tag in ('_all', '_zero', '_any'):
            q, f, w, e = (r[x+tag] for x in fields)
            check(HISTORIES >= q >= f >= w >= e and (m != '0' or w == e)
                  and all(r[x+tag] <= late[x+tag] for x in fields), k, 'deadline', tag)
        reasons = ('baseline', 'already', 'update', 'warning', 'control', 'mask')
        lost = sum(r['lost_'+x] for x in reasons)
        spans = [r[f'span_{j}s'] for j in range(8)]
        check(r['event_zero'] == lost+r['event_all'] and r['event_any'] == r['event_zero']+r['gained']
              and r['three_false'] <= lost and r['three_missed'] <= r['gained']
              and sum(spans) == r['event_all'] and sum(spans[1:]) == r['moved'] and not any(spans[int(h):]),
              k, 'losses and first times')
        sensitivity_rates(r, r['event_all'], lost, k)
    return fixed, roll


def check_bins(hist, totals):
    """A window present in j settings contributes at most min(j, k) to any k of them."""
    check(sum(j*h for j, h in enumerate(hist)) == sum(totals), 'setting totals')
    largest = sorted(totals, reverse=True)
    for k in range(1, len(totals)):
        check(sum(largest[:k]) <= sum(min(j, k)*h for j, h in enumerate(hist)),
              'infeasible recurrence', k)


def renderings(root, raw):
    skies = ('high-noon', 'backlight', 'cold-front', 'sunset', 'three-decks')
    arms = (('control', '0'), *product(AXES, ('-25', '25')))
    joint = ('right_without_forward', '25')
    keys = ('profile', 'clock', 'axis', 'shift_m')
    expected = {(p, 'shared', *a) for p in PROFILES for a in arms}
    support_fields = ('scheduled', 'all_usable', 'all_reports', 'all_times', 'all_quiet_times')
    stages = ('passages', *(k+'_passages' for k in support_fields[1:]))
    base = supplemental(root, 'projection_sky', (*keys, 'sky'),
                        {(*k, s) for k in expected for s in skies},
                        (*support_fields, 'all_report_passages', 'all_timed_response',
                         'usable', 'warnings', 'event'))
    data = supplemental(root, 'projection_sky_overlap', keys,
                        expected | {(p, 'shared', *joint) for p in PROFILES},
                        fractions=('every_per_schedule', 'every_per_eligible', 'omit_low', 'omit_high'))
    for profile in PROFILES:
        pc = profile, 'shared'
        ctrl = data[*pc, 'control', '0']
        sizes = [ctrl[k] for k in support_fields]
        groups = [ctrl[k] for k in stages]
        check(sizes[0] == N//5 and groups[0] == 9 and sizes == sorted(sizes, reverse=True)
              and groups == sorted(groups, reverse=True), pc, 'nested restrictions')
        for n, g in zip(sizes, groups):
            check(g <= n and bool(g) == bool(n), pc, 'passage coverage')
        for axis, shift in (*arms, joint):
            key = (*pc, axis, shift)
            row = data[key]
            i = -2 if axis == 'control' else -1
            n, g = sizes[i], groups[i]
            hist = [row['in_'+str(j)] for j in range(6)]
            check(all(row[k] == ctrl[k] for k in (*support_fields, *stages))
                  and n == row['eligible'] == sum(hist) and g == row['eligible_passages']
                  and row['occurrences'] == sum(j*h for j, h in enumerate(hist))
                  and ctrl['in_0'] == sizes[-1], key, 'eligible windows')
            check(row['every_per_schedule'] == round(hist[-1]/sizes[0], 8)
                  and row['every_per_eligible'] == (round(hist[-1]/n, 8) if n else None)
                  and bool(row['every_passages']) == bool(hist[-1])
                  and max(0, g-(n-hist[-1])) <= row['every_passages'] <= min(g, hist[-1]),
                  key, 'repeated outcomes')
            lo, hi = row['omit_low'], row['omit_high']
            check(row['empty_omissions'] == int(g == 1), key, 'empty omission')
            if g < 2:
                check(lo is None and hi is None, key, 'undefined range')
            else:
                check(lo is not None and hi is not None and lo <= row['every_per_eligible'] <= hi
                      and (lo == 0) == (row['every_passages'] <= 1)
                      and (hi == 0) == (hist[-1] == 0) and (lo == 1) == (hist[-1] == n),
                      key, 'omission range')
            if (axis, shift) == joint:
                # All eligible rightward copies warned, so the joint pattern is the complement.
                check(data[*pc, 'right', '25']['in_5'] == n and
                      hist == [data[*pc, 'along', '25']['in_'+str(5-j)] for j in range(6)],
                      key, 'directional comparison')
                continue
            earlier = [base[*key, sky] for sky in skies]
            overall = raw[*pc, axis, int(shift)]
            for r in earlier:
                check(all(r[k] == row[k] for k in support_fields)
                      and r['all_report_passages'] == groups[2]
                      and r['all_timed_response'] <= r['event'] <= r['warnings'] <= r['usable'],
                      key, 'prior summary')
            event = 'warnings' if axis == 'control' else 'gained_alerts'
            for field, column in [('usable', 'usable'), ('warnings', 'warnings'), ('event', event)]:
                check(sum(r[field] for r in earlier) == overall[column], key, field)
            check_bins(hist, [r['all_timed_response'] for r in earlier])
    return data['guarded', 'shared', *joint]


def audit(root=METRICS):
    rule = (('rule', RULES),)
    raw = load(root, 'report_projection')
    availability = load(root, 'projection_support')
    cutoff = load(root, 'projection_thresholds', rule)
    screen = load(root, 'projection_motion', rule)
    fits = load(root, 'projection_refit', (('train', CHOICES), ('test', CHOICES)))
    timing = load(root, 'projection_onset', rule, CHANGES)
    summaries = {}
    for key, r in raw.items():
        p, c, axis, m = key
        support(raw[p, c, *CONTROL], r, availability[key], key)
        for option in RULES:
            k = p, c, option, axis, m
            peer = cutoff[PROFILES[1-PROFILES.index(p)], c, option, axis, m]
            thresholds(r, availability[key], cutoff[k], peer, screen[k], k)
        for train, test in product(CHOICES, repeat=2):
            k = p, c, train, test, axis, m
            refit(fits[k], fits[p, c, 'original', test, axis, m], screen[p, c, 'train99', axis, m], summaries, k)
    limits(cutoff)
    for key, r in timing.items():
        onset(r, timing[*key[:3], 'control', *CONTROL], key)
    for module in (projection_figure, projection_onset_figure, projection_support_figure):
        module.series(root/module.SOURCE.name)
    joint = renderings(root, raw)
    return headlines(raw, availability, cutoff, screen, fits, timing, geometry(root, raw),
                     provenance(root, raw), intervals(root, raw, timing), joint)


def headlines(raw, availability, cutoff, screen, fits, timing, geometry_grid, optical, sensitivity, joint):
    pc = ('guarded', 'shared')
    fixed = (*pc, 'fixed')
    c = raw[*pc, *CONTROL]
    h = timing[*fixed, 'control', *CONTROL]
    rows = {}

    def add(name, n, d):
        check(isinstance(n, int) and isinstance(d, int) and 0 <= n <= d and d > 0, name)
        rows[name] = dict(count=n, denominator=d, percent=round(100.*n/d, 4))

    add('Control coverage', c['usable'], N)
    add('Five scenes | matched before control exclusion', joint['all_times'], joint['scheduled'])
    add('Five scenes | eligible passages', joint['eligible_passages'], joint['passages'])
    add('Five scenes | right warns and forward quiet per schedule', joint['in_5'], joint['scheduled'])
    add('Five scenes | right warns and forward quiet per eligible', joint['in_5'], joint['eligible'])
    training, replay, schedule = optical
    add('Passages sharing training motion', training['passages'], 9)
    add('Training proximity within 50 ms', training['within_50ms'], training['ticks'])
    add('Training proximity within 100 ms', training['within_100ms'], training['ticks'])
    add('Camera A replay | exact frame outputs', sum(r['exact'] for r in replay.values()),
        sum(r['common'] for r in replay.values()))
    first = replay['guarded',]
    add('Extra exposures | available A', first['left_n']-first['common'], first['left_n'])
    for axis, m in (CONTROL, ('along', 25), ('right', 25)):
        r = schedule['guarded', 'all', axis, str(m)]
        add(f'Full camera A {axis} {m} m | usable', r['full_warnings'], r['full_usable'])
    add('Ties among unsupported controls', availability[*pc, *CONTROL]['window_ambiguous'], N-c['usable'])
    for axis, m in (CONTROL, ('along', 25), ('right', 25), ('right', 100)):
        x = raw[*pc, axis, m]
        add(f'Fixed {axis} {m} m | usable', x['warnings'], x['usable'])
        if m:
            add(f'New {axis} {m} m | same reports', x['gained_alerts'], x['matched'])
    add('Coverage right 100 m', raw[*pc, 'right', 100]['usable'], N)
    large = raw[*pc, 'right', 100]
    add('New right 100 m | usable control', large['gained_alerts'], c['usable'])
    add('New right 100 m | all scheduled', large['gained_alerts'], N)
    add('Tied prefixes | all scheduled', availability[*pc, *CONTROL]['window_ambiguous'], N)
    paired = cutoff[*fixed, *CONTROL]
    add('Guarded alone warned | common mask', paired['own_only_warning'], paired['same_reports'])
    add('Silhouette alone warned | common mask', paired['other_only_warning'], paired['same_reports'])
    for axis, m in (CONTROL, ('right', 25)):
        x = cutoff[*pc, 'train99', axis, m]
        add(f'Calibrated {axis} {m} m | usable', x['warnings'], x['available'])
    nominal = screen[*pc, 'train99', *CONTROL]
    add('Largest concerned recording | false warnings', nominal['original_largest'], nominal['original_warnings'])
    for mode in CHOICES:
        groups = [fits[p, 'shared', mode, mode, *CONTROL] for p in PROFILES]
        add(f'Valid training omissions | {mode}', sum(x['valid_omissions'] for x in groups),
            sum(x['omissions'] for x in groups))
    for method in ('pooled', 'balanced'):
        values = [cutoff[p, c, rule, axis, sign*100][method+'_min_m']
                  for p, c, rule, axis, sign in product(PROFILES, CLOCKS, RULES, AXES, (-1, 1))]
        add(f'Qualifying signed series | {method}', sum(v is not None for v in values), len(values))
    for train in CHOICES:
        for axis, m in (CONTROL, ('along', 25), ('right', 25)):
            x = fits[*pc, train, 'motion', axis, m]
            add(f'Screened test, {train} training, {axis} {m} m', x['warnings'], x['available'])
    for shape, axis in product(('step', 'ramp'), AXES):
        x = timing[*fixed, shape, axis, 25]
        add(f'Incremental at 4 s | {shape} {axis} 25 m', x['incremental_4s'], x['scheduled'])
    add('Control by 8 s | quiet start', h['warned'], h['quiet'])
    block, rolling = sensitivity
    for axis, m in (CONTROL, ('along', 25), ('right', 25)):
        r = block[*pc, axis, str(m), 'encounter', '-125']
        shape = 'step' if m else 'control'
        t = rolling[*pc, shape, axis, str(m), '-125', '4']
        add(f'Persistent encounter {axis} | nominal events', r['persistent'], r['nominal'])
        add(f'Possible encounter {axis} | scheduled', r['possible'], HISTORIES)
        add(f'Persistent by 4 s {axis} | nominal events', t['event_all'], t['event_zero'])
        add(f'Persistent by 4 s {axis} | scheduled', t['event_all'], HISTORIES)
        add(f'Possible by 4 s {axis} | scheduled', t['event_any'], HISTORIES)
        add(f'First time changed {axis} | persistent by 4 s', t['moved'], t['event_all'])
    for axis in AXES:
        groups = [v for k, v in geometry_grid.items() if k[:4] == ('guarded', axis, 25, 'ideal_scaled')]
        low = [v for k, v in geometry_grid.items() if k[:4] == ('guarded', axis, 25, 'ideal_scaled')
               and k[-1] in ('[0,2.5)', '[2.5,5)')]
        add(f'Ideal shift below 5 | {axis} 25 m', sum(v['reference_windows'] for v in low),
            sum(v['reference_windows'] for v in groups))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metrics', type=Path, default=METRICS)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        results = audit(args.metrics)
    except (ValueError, KeyError, TypeError, OSError, ZeroDivisionError, csv.Error) as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(results, indent=2, allow_nan=False))
    else:
        print('Checked 4,143 public rows and three figure inputs.')
        print('Guarded with shared timing except for paired profiles, training omissions and qualifying series.')
        for name, row in results.items():
            print(f"{name:<53} {row['count']:>6,} / {row['denominator']:>6,}   {row['percent']:6.2f}%")
