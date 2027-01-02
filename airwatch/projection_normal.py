"""First-warning distance along the normal to the observed horizontal bearing."""
from collections import Counter
import math

from . import projection_vector_axes as axes
from .projection_vector_ellipse import cutoff
from .projection_vector_first import frequency, read


TABLE = 'projection_normal'
SUMMARY = TABLE+'_summary'
ARMS = {**axes.ARMS, 'forward': ('along', 25)}
ESTIMATORS = ('scalar', 'vector')
KEYS = ('row', 'stream', 'first', *ESTIMATORS)
STATS = ('stream', 'method', 'available', 'minimum_ratio', 'median_abs_target_m',
         'median_error_m', 'median_abs_error_m', 'p90_abs_error_m')
LIMITS = (0., 5., 10., 25., math.inf)
BINS = tuple(range(-4, 5))


def require(ok):
    if not ok:
        raise ValueError('incompatible distance frequencies or quantiles')


def band(x):
    """Signed bin index. The endpoint nearer zero is open except for the singleton zero."""
    require(math.isfinite(x))
    return next(i for i, limit in enumerate(LIMITS) if abs(x) <= limit)*(-1 if x < 0 else 1)


def reference():
    """Reconstruct the first warning times independently of any distance estimates."""
    old = read(axes.TABLE)
    _, groups = axes.summarize(old)
    by_row, pooled = Counter(), Counter()
    for row in old:
        by_row[frequency(row['row']), row['stream'], row['first']] += frequency(row['encounters'])
    for row in read('projection_vector_schedule'):
        for arm in ('control', 'forward', 'right'):
            pooled[arm, cutoff(row[arm])] += frequency(row['encounters'])
    return groups, by_row, pooled


def summarize(rows):
    groups, expected, schedule = reference()
    cells = [{arm: Counter() for arm in ARMS} for _ in groups]
    seen, by_row, pooled = set(), Counter(), Counter()
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        key = tuple(str(row[k]) for k in KEYS)
        i, arm, t, a, b = key
        i = frequency(i)
        n = frequency(row['encounters'])
        require(0 < i <= len(groups) and arm in ARMS and key not in seen and n > 0)
        seen.add(key)
        if arm != 'forward':
            by_row[i, arm, t] += n
        if arm != 'left':
            pooled[arm, t] += n
        c = cells[i-1][arm]
        c['scheduled'] += n
        c[t] += n
        if t in ('unusable', 'quiet'):
            require(a == b == '-')
            continue
        require(t in axes.TIMES)
        c['warn'] += n
        for method, code in zip(ESTIMATORS, (a, b), strict=True):
            if code == 'U':
                c[method, 'unavailable'] += n
                continue
            require(code in {str(x) for x in BINS})
            k = int(code)
            c[method, 'available'] += n
            c[method, k] += n
            c[method, 'within'] += n*(abs(k) <= 1)
        if a == 'U':
            require(b == 'U')
        if b != 'U':
            inside = abs(int(a)) <= 1, abs(int(b)) <= 1
            c['paired', *inside] += n
    require(by_row == expected and pooled == schedule)
    prior = read('projection_vector_ellipse_groups')
    for cell, old, r in zip(cells, groups, prior, strict=True):
        c = cell['forward']
        require(c['warn'] == int(r['forward_warn']) and c['scheduled'] == int(r['scheduled']))
        require(c['unusable'] == old['control']['unusable'])
        require(cell['right'] == cell['left'])
    totals = {a: sum((g[a] for g in cells), Counter()) for a in ARMS}
    return totals, cells


def bounds(histogram, p):
    """Bracket an interpolated quantile using both adjacent ranks and their bins."""
    size = sum(histogram.values())
    require(size > 0 and 0 <= p <= 1)
    x = (size-1)*p

    def interval(rank):
        for k in sorted(histogram):
            rank -= histogram[k]
            if rank < 0:
                if k < 0:
                    return -LIMITS[-k], -LIMITS[-k-1]
                if k > 0:
                    return LIMITS[k-1], LIMITS[k]
                return 0., 0.
        raise ValueError('rank outside histogram')

    left = interval(math.floor(x))
    if x == math.floor(x):
        return left
    w = x-math.floor(x)
    return tuple((1-w)*lo+w*hi for lo, hi in zip(left, interval(math.ceil(x)), strict=True))


def verify(stats, totals):
    values = {}
    for row in stats:
        require(set(row) == set(STATS))
        arm, method = row['stream'], row['method']
        require(arm in ARMS and method in ESTIMATORS and (arm, method) not in values)
        c = totals[arm]
        require(frequency(row['available']) == c[method, 'available'] > 0)
        fields = [float(row[k]) for k in STATS[3:]]
        require(all(math.isfinite(x) for x in fields))
        ratio, target, bias, median, high = fields
        require(0 <= ratio <= 1 and 0 <= target <= abs(ARMS[arm][1]))
        require(ratio > 0 or totals[arm]['scalar', 'unavailable'] > 0)
        require(abs(bias) <= median+1e-6 and 0 <= median <= high)
        signed = {k: c[method, k] for k in BINS}
        absolute = Counter()
        for k, n in signed.items():
            absolute[abs(k)] += n
        for val, hist, prob in ((bias, signed, .5), (median, absolute, .5), (high, absolute, .9)):
            lo, hi = bounds(hist, prob)
            require(lo-1e-6 <= val <= hi+1e-6)
        values[arm, method] = dict(zip(STATS[3:], fields, strict=True))
    require(len(values) == len(ARMS)*len(ESTIMATORS))
    for arm, c in totals.items():
        a, b = (values[arm, k] for k in ESTIMATORS)
        if c['scalar', 'available'] == c['vector', 'available']:
            require(all(a[k] == b[k] for k in STATS[3:5]))
    return values


def rates(c, name):
    return [100*c[name, 'within']/c[key] if c[key] else None for key in ('warn', 'scheduled')]


def omissions(totals, groups, arm, name):
    c = totals[arm]
    return [rates(c-g[arm], name)[0] for g in groups]


def report(rows, stats):
    totals, groups = summarize(rows)
    values = verify(stats, totals)
    for arm, c in totals.items():
        print(arm, 'scheduled, unusable, quiet, warned, 6, 10, 14',
              *(c[k] for k in ('scheduled', 'unusable', 'quiet', 'warn', *axes.TIMES)))
        print('within 5 m, scalar only and vector only', c['paired', True, False], c['paired', False, True])
        for method in ESTIMATORS:
            pct = rates(c, method)
            omit = [x for x in omissions(totals, groups, arm, method) if x is not None]
            print(method, 'signed bins', [c[method, k] for k in BINS])
            print('within 5 m', c[method, 'within'], 'rates', pct, 'omissions',
                  (min(omit), max(omit)) if omit else None)
            print(values[arm, method])


if __name__ == '__main__':
    report(read(TABLE), read(SUMMARY))
