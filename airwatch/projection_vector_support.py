"""Paired projections of the report-error ellipses across the aircraft course."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite, log, sqrt
from typing import NamedTuple

from . import projection_vector_axes as axes
from . import projection_vector_followup as prior
from .projection_vector_first import frequency, read
from .projection_vector_followup import DELAYS, line, rate


TABLE = 'projection_vector_support'
WIDTHS = TABLE+'_widths'
KEYS = ('row', 'delay', 'control_warn', 'rule')
RULES = ('nominal', 'wider')
FIELDS = ('n', 'point', 'right', 'rp', 'rn', 'lp', 'ln', 'both', 'wide', 'point_wide',
          'miss', 'miss_both')


class Result(NamedTuple):
    point: str
    right: str
    left: str
    wide: bool
    missed: bool


def require(ok):
    if not ok:
        raise ValueError('incompatible paired interval evidence')


def classify(error, width, shift=25):
    """Classify the two projections using only the unshifted component and half width.

    P / N denote wholly on the correct / wrong side. Z includes either zero
    endpoint. Point codes match the first-warning reversal comparison.
    """
    require(all(isfinite(x) for x in (error, width, shift)) and width >= 0 and shift > 0)

    def side(x):
        return 'P' if x > width else 'N' if x < -width else 'Z'

    labels = side(shift+error), side(shift-error)
    point = 'B' if abs(error) < shift else 'R' if error > 0 else 'L'
    return Result(point, *labels, width >= shift, abs(error) > width)


def counts(r):
    both = r.right == r.left == 'P'
    return Counter(n=1, point=int(r.point == 'B'), right=int(r.point in 'BR'),
                   rp=int(r.right == 'P'), rn=int(r.right == 'N'),
                   lp=int(r.left == 'P'), ln=int(r.left == 'N'),
                   both=int(both), wide=int(r.wide), point_wide=int(r.wide and r.point == 'B'),
                   miss=int(r.missed), miss_both=int(both and r.missed))


def check_counts(c):
    n, p, a = c['n'], c['point'], c['both']
    require(n > 0 and a <= p <= c['right'] <= n)
    require(c['rp'] <= c['right'] and c['rn'] <= n-c['right'])
    require(c['lp'] <= n+p-c['right'] and c['ln'] <= c['right']-p)
    # A wrong interval forces the other copy wholly onto the correct side.
    require(c['rn']+a <= c['lp'] and c['ln']+a <= c['rp'])
    require(c['rp']+c['lp']-a <= n)
    require(c['rn']+c['ln']+c['miss_both'] <= c['miss'] <= n-a+c['miss_both'])
    require(c['miss_both'] <= a)
    require(c['point_wide'] <= c['wide'] <= n-p+c['point_wide'])
    require(a+c['point_wide'] <= p)
    # Outside the paired-point region, every narrow interval misses the imposed component.
    require(n-p-c['wide']+c['point_wide']+c['miss_both'] <= c['miss'] <= n-c['point_wide'])


def expected_counts():
    source = read(prior.TABLE)
    totals, panels = prior.summarize(source)
    expected = defaultdict(Counter)
    for r in source:
        for d in DELAYS:
            v = prior.evaluate(r['control'], r['course'], d)
            if v.state != 'updated':
                continue
            n = frequency(r['encounters'])
            expected[frequency(r['row']), d, int(v.control)].update(
                n=n, point=n*(v.sign == 'B'), right=n*(v.sign in 'BR'))
    return totals, panels, expected


def summarize(rows):
    totals, panels, expected = expected_counts()
    cells = {}
    for row in rows:
        require(set(row) == {*KEYS, *FIELDS})
        i, d, flag = (frequency(row[f]) for f in KEYS[:-1])
        rule = row['rule']
        key = i, d, flag
        require(rule in RULES and key in expected and (*key, rule) not in cells)
        c = Counter({f: frequency(row[f]) for f in FIELDS})
        check_counts(c)
        require(all(c[f] == expected[key][f] for f in ('n', 'point', 'right')))
        cells[*key, rule] = c
    require(len(cells) == len(expected)*len(RULES))
    for key in expected:
        first, second = (cells[*key, r] for r in RULES)
        for f in ('rp', 'rn', 'lp', 'ln', 'both', 'miss', 'miss_both'):
            require(first[f] >= second[f])
        for f in ('wide', 'point_wide'):
            require(first[f] <= second[f])
        require(first['wide']-first['point_wide'] <= second['wide']-second['point_wide'])
    _, original = axes.summarize(read(axes.TABLE))
    broad = read('projection_vector_ellipse_groups')
    groups = []
    for i, g in enumerate(panels, 1):
        block = {}
        for d in DELAYS:
            for rule in RULES:
                c = sum((cells.get((i, d, flag, rule), Counter()) for flag in (0, 1)), Counter())
                c['scheduled'] = g[d]['n']
                require(c['n'] == g[d]['updated'])
                block[d, rule] = c
        for arm, prefix in [('right', 'r'), ('left', 'l')]:
            for side in ('P', 'N'):
                f = prefix+side.lower()
                require(block[0, 'nominal'][f] == original[i-1][arm]['course_interval', side])
                if arm == 'right':
                    require(block[0, 'wider'][f] == int(broad[i-1]['three_right_'+side]))
        groups.append(block)
    pooled = {key: sum((g[key] for g in groups), Counter()) for key in groups[0]}
    controls = {(d, rule): sum((v for (_, t, f, r), v in cells.items() if f and t == d and r == rule),
                              Counter()) for d, rule in pooled}
    for d, rule in pooled:
        require(controls[d, rule]['n'] == totals[d]['control'])
        require(controls[d, rule]['point'] == totals[d]['control_both'])
    return pooled, controls, groups


def sensitivity(groups):
    n = [g[0, 'nominal']['scheduled'] for g in groups]
    gain = [g[8, 'nominal']['both']-g[0, 'nominal']['both'] for g in groups]
    changes = [Fraction(100*a, b) for a, b in zip(gain, n, strict=True)]
    left = [Fraction(100*(sum(gain)-a), sum(n)-b) for a, b in zip(gain, n, strict=True)]
    return (Fraction(100*sum(gain), sum(n)), sum(changes)/len(groups),
            min(left), max(left), sum(x > 0 for x in changes))


def lines(data):
    pooled, controls, groups = data
    for (d, rule), c in pooled.items():
        yield line([d, rule.title(), c['n'], c['point'], c['point_wide'],
                    c['point']-c['point_wide']-c['both'], c['both'],
                    rate(c['both'], c['scheduled']), rate(c['both'], c['n'])])
    for (d, rule), c in pooled.items():
        yield line([d, rule.title(), c['rp'], c['n']-c['rp']-c['rn'], c['rn'],
                    c['lp'], c['n']-c['lp']-c['ln'], c['ln']])
    for key, c in pooled.items():
        u = controls[key]
        yield line([key[0], key[1].title(), c['wide'], c['miss'], c['miss_both'],
                    u['n'], u['point'], u['both'], u['miss']])
    for i, g in enumerate(groups, 1):
        a, b = g[0, 'nominal'], g[8, 'nominal']
        yield line([i, a['scheduled'], a['n'], a['both'], b['n'], b['point'], b['both'],
                    f"{100*(b['both']-a['both'])/a['scheduled']:+.2f}"])


def widths(rows, pooled):
    """Check summaries quoted to the millimeter against the two ellipse multipliers."""
    by_key = {}
    for r in rows:
        require(set(r) == {'delay', 'rule', 'n', 'minimum_m', 'median_m'})
        key = frequency(r['delay']), r['rule']
        require(key in pooled and key not in by_key)
        c = pooled[key]
        require(frequency(r['n']) == c['n'])
        low, mid = (float(r[field]) for field in ('minimum_m', 'median_m'))
        require(isfinite(mid) and 0 < low <= mid)
        require((c['wide'] == c['n'] or low <= 25) and (low >= 25 or c['wide'] < c['n']))
        by_key[key] = low, mid
    require(set(by_key) == set(pooled))
    ratio = sqrt(log(.05/3)/log(.05))
    for delay in DELAYS:
        for a, b in zip(by_key[delay, 'nominal'], by_key[delay, 'wider'], strict=True):
            require(abs(a*ratio-b) <= (1+ratio)*.0005)
    return by_key


def width_lines(values):
    for (d, rule), (low, mid) in sorted(values.items()):
        yield line([d, rule.title(), f'{low:.2f}', f'{mid:.2f}'])


def report(rows, summaries):
    data = summarize(rows)
    print(*lines(data), sep='\n')
    print(*width_lines(widths(summaries, data[0])), sep='\n')
    print('Pooled, equal, omit low/high, positive', *(round(float(a), 2) for a in sensitivity(data[2])))


if __name__ == '__main__':
    report(read(TABLE), read(WIDTHS))
