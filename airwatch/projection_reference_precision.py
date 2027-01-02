"""Sensitivity of two fixed first-warning comparisons to a common reference radius."""
from collections import Counter
from fractions import Fraction
from math import isfinite

from . import projection_normal_reference as base
from .projection_normal_control import display, percent
from .projection_vector_first import frequency, read


RADII_CM = (0, 50, 100, 150, 200, 250, 500)
BUDGETS = tuple(sorted(set(RADII_CM) | {2*r for r in RADII_CM}))
LIMIT_M = 5
TABLE = 'projection_reference_precision'
KEYS = ('row', 'stream', 'budget_cm')
TOLERANCE = ('within', 'outside', 'tol_open')
RANK = ('measured', 'zero', 'tie', 'rank_open')
COUNTS = (*TOLERANCE, *RANK, 'both')


def require(ok):
    if not ok:
        raise ValueError('inconsistent reference precision comparison')


def classify(measured, error, ratio, budget_cm):
    """Classify an error interval about the simulated result on a fixed set of pairs.

    Error = measured minus the actual report discrepancy. Ratio = length of the
    sum of unit bearings divided by the pair count. The effective budget equals
    one radius for centers on truth and twice the radius for all allowed centers.
    """
    require(all(type(v) in (int, float, Fraction) and isfinite(v) for v in (measured, error, ratio)))
    require(0 < ratio <= 1 and type(budget_cm) is int and budget_cm >= 0)
    scale = 100*ratio
    clearance = (LIMIT_M-abs(error))*scale
    if clearance >= budget_cm:
        tolerance = 'within'
    elif clearance < -budget_cm:
        tolerance = 'outside'
    else:
        tolerance = 'unresolved'

    # Compare both estimates against the SAME uncertain target. The errors
    # are e and e - measured. The squared error difference is linear in e.
    twice = (measured-2*error)*scale*(1 if measured >= 0 else -1)
    if measured == 0 or (budget_cm == 0 and twice == 0):
        winner = 'tie'
    elif twice > 2*budget_cm:
        winner = 'measured'
    elif twice < -2*budget_cm:
        winner = 'zero'
    else:
        winner = 'unresolved'
    return tolerance, winner


def record(counts, measured, error, ratio):
    """Keep only outcome counts, after scoring against the report-epoch target."""
    for budget in BUDGETS:
        relation, winner = classify(measured, error, ratio, budget)
        counts[budget, 'tol_open' if relation == 'unresolved' else relation] += 1
        counts[budget, 'rank_open' if winner == 'unresolved' else winner] += 1
        counts[budget, 'both'] += relation == 'within' and winner == 'measured'


def aggregate(index, counters):
    for arm in base.ARMS:
        for budget in BUDGETS:
            row = dict(row=index, stream=arm, budget_cm=budget)
            row.update({name: counters[arm][budget, name] for name in COUNTS})
            yield row


def summarize(rows):
    source = read(base.TABLE)
    _, groups = base.summarize(source)
    joint = Counter()
    for r in source:
        if r['closer'] == 'measured' and abs(int(r['report_error'])) <= 1:
            joint[frequency(r['row']), r['stream']] += frequency(r['encounters'])
    cells = {}
    for row in rows:
        require(set(row) == {*KEYS, *COUNTS})
        i, arm, budget = frequency(row['row']), row['stream'], frequency(row['budget_cm'])
        key = i, arm, budget
        require(1 <= i <= len(groups) and arm in base.ARMS and budget in BUDGETS and key not in cells)
        ref = groups[i-1][arm]
        c = Counter({k: frequency(row[k]) for k in COUNTS})
        for k in ('warn', 'scheduled', 'quiet', 'unusable'):
            c[k] = ref[k]
        require(all(sum(c[k] for k in margin) == c['warn'] for margin in (TOLERANCE, RANK)))
        require(c['within']+c['measured']-c['warn'] <= c['both'] <= min(c['within'], c['measured']))
        require(c['within'] <= ref['report_error', 'within'] <= c['within']+c['tol_open'])
        require(c['measured'] <= ref['measured'] and c['zero'] <= ref['zero'] and c['tie'] <= ref['tie'])
        if not budget:
            require(c['tol_open'] == c['rank_open'] == 0 and c['both'] == joint[i, arm])
        cells[key] = c
    require(len(cells) == len(groups)*len(base.ARMS)*len(BUDGETS))
    for i in range(1, len(groups)+1):
        for budget in BUDGETS:
            require(all(cells[i, 'left', budget][k] == cells[i, 'right', budget][k] for k in TOLERANCE))
        for arm in base.ARMS:
            for small, big in zip(BUDGETS, BUDGETS[1:]):
                a, b = cells[i, arm, small], cells[i, arm, big]
                require(all(b[k] <= a[k] for k in ('within', 'outside', 'measured', 'zero', 'tie', 'both')))
                require(a['both']-b['both'] <= a['within']-b['within']+a['measured']-b['measured'])
    totals = {(arm, budget): sum((cells[i, arm, budget] for i in range(1, len(groups)+1)), Counter())
              for arm in base.ARMS for budget in BUDGETS}
    return totals, cells


def rates(c):
    return percent(c['both'], c['warn']), percent(c['both'], c['scheduled'])


def omission_range(totals, cells, arm, budget):
    total = totals[arm, budget]
    omitted = [rates(total-c)[1] for (_, a, b), c in cells.items() if (a, b) == (arm, budget)]
    values = [v for v in omitted if v is not None]
    return (min(values), max(values)) if values else (None, None)


def report(rows):
    totals, cells = summarize(rows)
    for arm in base.ARMS:
        print(arm, 'scheduled, unusable, quiet, warned',
              *(totals[arm, 0][k] for k in ('scheduled', 'unusable', 'quiet', 'warn')))
        print('budget_cm', *COUNTS, 'joint % per warning, per scheduled, scheduled omission range')
        for budget in BUDGETS:
            c = totals[arm, budget]
            values = (*rates(c), *omission_range(totals, cells, arm, budget))
            print(budget, *(c[k] for k in COUNTS), *map(display, values))


if __name__ == '__main__':
    report(read(TABLE))
