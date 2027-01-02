"""Compare the injected component with the total report discrepancy on identical warnings."""
from collections import Counter
import math

from . import projection_normal as prior
from .projection_normal import ARMS, BINS, band, bounds, frequency, read


TABLE = 'projection_normal_reference'
SUMMARY = TABLE+'_summary'
KEYS = ('row', 'stream', 'first', 'shift_error', 'report_error', 'report_target', 'closer')
MEASURES = ('shift_error', 'report_error', 'image', 'motion', 'noise', 'shift_target', 'report_target')
NUMBERS = ('median_m', 'median_abs_m', 'p90_abs_m')
HIST = tuple('bin_'+str(i) for i in BINS)
STATS = ('stream', 'quantity', 'warnings', *NUMBERS, *HIST)
LABELS = {str(i) for i in BINS}
PAIRS = ((True, True), (True, False), (False, True), (False, False))


def require(ok):
    if not ok:
        raise ValueError('inconsistent signed components or first-warning comparison')


def comparison(shift_error, report_error, target):
    a, b = abs(report_error), abs(target)
    closer = 'measured' if a < b else 'zero' if a > b else 'tie'
    return band(shift_error), band(report_error), band(target), closer


def summarize(rows):
    original = read(prior.TABLE)
    totals, groups = prior.summarize(original)
    expected, seen, found = Counter(), set(), Counter()
    for r in original:
        expected[r['row'], r['stream'], r['first'], r['scalar']] += frequency(r['encounters'])
    cells = [{arm: Counter() for arm in ARMS} for _ in groups]
    for r in rows:
        require(set(r) == {*KEYS, 'encounters'})
        key = tuple(str(r[k]) for k in KEYS)
        label, arm, t, s, e, y, closer = key
        i, n = frequency(label)-1, frequency(r['encounters'])
        require(0 <= i < len(groups) and arm in ARMS and key not in seen and n > 0)
        seen.add(key)
        found[key[:4]] += n
        c = cells[i][arm]
        c['scheduled'] += n
        c[t] += n
        if t in ('unusable', 'quiet'):
            require(s == e == y == closer == '-')
            continue
        require(t in prior.axes.TIMES and {s, e, y} <= LABELS)
        require(closer in ('measured', 'zero', 'tie'))
        a, b, d = abs(int(s)), abs(int(e)), abs(int(y))
        if b != d:
            require(closer == ('measured' if b < d else 'zero'))
        elif b == 0:
            require(closer == 'tie')
        c['warn'] += n
        for k, code in zip(('shift_error', 'report_error', 'report_target'), (s, e, y), strict=True):
            c[k, int(code)] += n
            c[k, 'within'] += n*(abs(int(code)) <= 1)
        c['change', a <= 1, b <= 1] += n
        c['zero_check', b <= 1, d <= 1] += n
        c['tail', a == 4, b == 4] += n
        c[closer] += n
    require(found == expected)
    for group in cells:
        for name in ('shift_error', 'report_error'):
            require(all(group['right'][name, i] == group['left'][name, i] for i in BINS))
    output = {a: sum((g[a] for g in cells), Counter()) for a in ARMS}
    for arm, c in output.items():
        require(c['warn'] == totals[arm]['warn'] == c['measured']+c['tie']+c['zero'])
        require(c['scheduled'] == c['warn']+c['unusable']+c['quiet'])
    return output, cells


def verify(stats, totals):
    earlier, _ = prior.summarize(read(prior.TABLE))
    old = prior.verify(read(prior.SUMMARY), earlier)
    values = {}
    for r in stats:
        require(set(r) == set(STATS))
        arm, name = r['stream'], r['quantity']
        require(arm in ARMS and name in MEASURES and (arm, name) not in values)
        bins = {k: frequency(r[h]) for k, h in zip(BINS, HIST, strict=True)}
        require(frequency(r['warnings']) == sum(bins.values()) == totals[arm]['warn'] > 0)
        if name in ('shift_error', 'report_error', 'report_target'):
            require(all(totals[arm][name, k] == bins[k] for k in BINS))
        absolute = Counter()
        for k, n in bins.items():
            absolute[abs(k)] += n
        numbers = tuple(float(r[k]) for k in NUMBERS)
        require(all(math.isfinite(x) for x in numbers))
        median, medabs, high = numbers
        require(abs(median) <= medabs+1e-8 and 0 <= medabs <= high)
        for x, hist, prob in ((median, bins, .5), (medabs, absolute, .5), (high, absolute, .9)):
            lo, hi = bounds(hist, prob)
            require(lo-1e-8 <= x <= hi+1e-8)
        prior_stats = old[arm, 'scalar']
        if name == 'shift_target':
            require(abs(prior_stats['median_abs_target_m']-medabs) <= 1e-8)
            require(high <= abs(ARMS[arm][1])+1e-8 and not absolute[4])
            if arm == 'control':
                require(absolute[0] == sum(bins.values()))
        if name == 'shift_error':
            require(all(abs(x-prior_stats[k]) <= 1e-8 for x, k in zip(numbers, prior.STATS[5:], strict=True)))
        values[arm, name] = (numbers, bins)
    require(len(values) == len(ARMS)*len(MEASURES))
    for name in ('shift_error', 'report_error', 'image', 'motion', 'noise', 'shift_target'):
        (a, x), (b, y) = (values[arm, name] for arm in ('right', 'left'))
        sign = -1 if name == 'shift_target' else 1
        require(all(x[k] == y[sign*k] for k in BINS))
        require(all(abs(l-r) <= 1e-8 for l, r in zip(a, (sign*b[0], *b[1:]), strict=True)))
    (a, x), (b, y) = (values['control', name] for name in ('noise', 'report_target'))
    require(x == y and all(abs(l-r) <= 1e-8 for l, r in zip(a, b, strict=True)))
    return values


def report(rows, stats):
    totals, groups = summarize(rows)
    values = verify(stats, totals)
    for arm, c in totals.items():
        print(arm, 'scheduled, unusable, quiet, warned', *(c[k] for k in ('scheduled', 'unusable', 'quiet', 'warn')))
        for pair in ('change', 'tail', 'zero_check'):
            print(pair, 'both, first only, second only, neither', *(c[pair, x, y] for x, y in PAIRS))
        print('closer measured, tie, zero', c['measured'], c['tie'], c['zero'])
        for name in MEASURES:
            x, hist = values[arm, name]
            print(name, *x, 'negative, zero, positive', sum(hist[k] for k in BINS if k < 0),
                  hist[0], sum(hist[k] for k in BINS if k > 0))
            if name in ('shift_error', 'report_error'):
                omit = [y for y in prior.omissions(totals, groups, arm, name) if y is not None]
                print('within 5 m, per warning %, per scheduled %, omission min and max',
                      c[name, 'within'], *prior.rates(c, name), min(omit), max(omit))


if __name__ == '__main__':
    report(read(TABLE), read(SUMMARY))
