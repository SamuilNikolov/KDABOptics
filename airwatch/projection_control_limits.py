"""Verify the exploratory threshold limits and pooled versus passage counts in Section VI-B."""
from collections import Counter
from math import isclose
from statistics import mean, stdev

from .projection_frame_support import read
from .projection_vector_first import frequency


LEVELS = (5, 10, 15, 20, 25, 40, 60, 100)
DIRECTIONS = {'forward': ('along', 1), 'behind': ('along', -1),
              'right': ('right', 1), 'left': ('right', -1)}
RULES = ('fixed', 'original', 'other_passages')
TABLE = 'projection_control_limits'


def require(ok):
    if not ok:
        raise ValueError('inconsistent control limits')


def grid(rows):
    selected = [r for r in rows if (r['profile'], r['clock']) == ('guarded', 'shared')]
    cells = {(r['axis'], int(r['shift_m'])): r for r in selected}
    domain = {(axis, sign*m) for axis, sign in DIRECTIONS.values() for m in LEVELS}
    require(len(cells) == len(selected) and set(cells) == domain | {('control', 0)})
    return cells


def limits(rows, fixed):
    """Apply the two integer inequalities separately at each level, then intersect tails."""
    data, original = grid(rows), grid(fixed)
    control = data['control', 0]
    n, w, ties = (frequency(control[k]) for k in ('controls', 'control_warnings', 'tied'))
    require(n == frequency(control['usable']) and w == frequency(control['warnings']))
    require(w <= n//20 < w+ties <= n and n//20 == frequency(control['budget']))
    require(float(control['boundary']) >= 5)
    result = {}
    for key, row in data.items():
        parent = original[key]
        require(all(row[k] == control[k] for k in ('controls', 'control_warnings', 'boundary',
                                                   'tied', 'budget', 'scheduled')))
        for x, y in (('scheduled', 'windows'), ('usable', 'usable'), ('paired', 'matched'),
                     ('fixed_warnings', 'warnings')):
            require(row[x] == parent[y])
        total, usable, raw, paired, quiet, gained, cleared = (
            frequency(row[k]) for k in ('scheduled', 'usable', 'warnings', 'paired', 'quiet', 'gained', 'cleared'))
        require(raw <= frequency(parent['warnings']) <= usable <= total)
        require(gained <= quiet <= paired <= min(n, usable) and cleared <= paired-quiet <= w)
        require(quiet <= n-w and paired+frequency(row['changed'])+frequency(row['gained_support']) == usable)
        require(n-frequency(row['lost_support'])+frequency(row['gained_support']) == usable)
        extra = 0
        for name in ('changed', 'gained_support'):
            extra += frequency(row[name+'_warnings'])
            require(frequency(row[name+'_warnings']) <= frequency(row[name]))
        require(raw == paired-quiet+gained-cleared+extra)
        covered, responded = 3*usable >= 2*total, 10*raw >= 9*usable > 0
        require(frequency(row['coverage_ok']) == covered and frequency(row['response_ok']) == responded)
        if key[1]:
            require(frequency(row['level_ok']) == (covered and responded))
            result[key] = covered and responded
    answer = {}
    for name, (axis, sign) in DIRECTIONS.items():
        passing = [m for m in LEVELS if result[axis, sign*m]]
        through = [m for m in LEVELS if all(k in passing for k in LEVELS if k >= m)]
        for m in LEVELS:
            require(frequency(data[axis, sign*m]['through_ok']) == (m in through))
        answer[name] = passing, through
    return answer


def moments(row, sample):
    """The original calibration histories are excluded from all 64-repeat summaries."""
    require(len(sample) == frequency(row['repeats']) == 64)
    for k, v in (('low', min(sample)), ('high', max(sample)), ('average', mean(sample)),
                 ('sd', stdev(sample)), ('mcse', stdev(sample)/8)):
        require(isclose(float(row[k]), v, abs_tol=5.1e-9, rel_tol=0))


def pooled(rows, transfer, weights):
    """Reconcile the joint counts with previously published marginal summaries."""
    tab = {r: Counter() for r in RULES}
    for r in rows:
        key = r['rule']
        status, k, n = (frequency(r[x]) for x in ('pooled_pass', 'passages_passing', 'panels'))
        require(key in tab and status <= 1 and k <= 9 and n > 0 and (status, k) not in tab[key])
        tab[key][status, k] = n
    primary = [r for r in transfer if r['clock'] == 'shared' and r['rule'] in RULES]
    checks = {(r['rule'], r['axis'], r['measure']): r for r in primary}
    require(len(primary) == len(checks))
    baseline = [r for r in weights if r['clock'] == 'shared' and r['sample'] == 'full']
    rates = {(r['rule'], r['measure']): r for r in baseline}
    require(len(baseline) == len(rates))
    for rule, hist in tab.items():
        require(sum(hist.values()) == 64)
        states, counts = zip(*hist.elements())
        for field, values in [('control_ok', states), ('passages_ok', counts),
                              ('every_passage_ok', [int(k == 9) for k in counts])]:
            summary = checks[rule, 'control', field]
            moments(summary, values)
            if field != 'passages_ok':
                require(sum(values) == frequency(summary['passed']))
        require(sum(states) == frequency(rates[rule, 'pooled_pct']['passed']))
        for avg, name in [('response_pct', 'pooled_pct'), ('equal_response_pct', 'passage_mean_pct')]:
            for field in ('original', 'average', 'sd', 'low', 'high'):
                require(checks[rule, 'control', avg][field] == rates[rule, name][field])
        require(float(rates[rule, 'passages']['low']) == float(rates[rule, 'passages']['high']) == 9)
        for axis, alerts in [('along', 0), ('right', 64)]:
            for field, expected in [('coverage_ok', 64), ('response_ok', alerts),
                                    ('all_ok', min(alerts, sum(states)))]:
                require(frequency(checks[rule, axis, field]['passed']) == expected)
    return tab


def summary():
    levels = limits(read('projection_common_threshold'), read('report_projection'))
    tab = pooled(read(TABLE), read('projection_common_transfer'), read('projection_common_weight'))
    print('Guarded, shared timing. Individual levels and levels passing through 100 m.')
    for direction, (individual, through) in levels.items():
        print(direction, individual, through)
    print('Unshifted controls. Pooled passes among 64 repeats, then pooled passes with only three of nine passages passing.')
    for rule, h in tab.items():
        print(rule, sum(h[1, k] for k in range(10)), h[1, 3])


if __name__ == '__main__':
    summary()
