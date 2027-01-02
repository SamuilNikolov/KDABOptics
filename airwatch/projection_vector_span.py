"""Reproduce the fixed-count comparison of first and later lateral fits."""
from collections import Counter
from fractions import Fraction
from itertools import combinations
from math import comb

from . import projection_vector_reversal as prior
from .projection_vector_first import frequency, read


TABLE = 'projection_vector_span'
CHOICES = TABLE+'_choices'
KEYS = ('row', 'control_warn', 'k')
SIZE = ('count', 'pairs', 'early_s', 'late_s', 'span_s')
JOINT = {'es': ('early', 'spread'), 'ls': ('late', 'spread'),
         'sa': ('spread', 'all'), 'ea': ('early', 'all')}
SUBSETS = ('count', 'spread', 'trials', 'success', 'unavailable', 'always', 'some', 'never')


RULES = ('early', 'spread', 'late', 'all')
FIELDS = (*SIZE, *RULES, *(r+'_u' for r in RULES), *JOINT)


def require(ok):
    if not ok:
        raise ValueError('incompatible paired observation schedules')


def select(slots):
    """Return original receipt indices, preserving each pair's assigned exposure."""
    times = tuple(slots)
    require(all(type(s) is int and 0 <= s < 12 for s in times))
    require(tuple(sorted(set(times))) == times)
    counts = tuple(sum(s//4 == i for s in times) for i in range(3))
    require(min(counts) >= 2)
    k, n = counts[0], len(times)
    # Round j*(n-1)/(k-1) to the nearest integer, choosing the lower rank at a tie.
    ranks = ((2*j*(n-1)+k-2)//(2*(k-1)) for j in range(k))
    spread = tuple(times[r] for r in ranks)
    return dict(early=times[:k], spread=spread, late=times[-k:], all=times)


def anchored(slots):
    """All matched-count subsets retaining the first and last valid receipts."""
    choices = select(slots)
    times = choices['all']
    return tuple((times[0], *inside, times[-1])
                 for inside in combinations(times[1:-1], len(choices['early'])-2))


def keyed(rows, keys, fields):
    seen = set()
    for r in rows:
        require(set(r) == {*keys, *fields})
        key = tuple(frequency(r[k]) for k in keys)
        require(key not in seen)
        seen.add(key)
        c = Counter({f: frequency(r[f]) for f in fields})
        require(c['count'] > 0)
        yield key, c


def expected_rows():
    rows = read(prior.TABLE)
    prior.summarize(rows)
    expected = {}
    for r in rows:
        if r['coverage'] != 'full':
            continue
        key = int(r['row']), int(r['control_warn'])
        c = expected.setdefault(key, Counter())
        n = int(r['encounters'])
        c['count'] += n
        a, _, b = r['course']
        for field, event in (('early', a == 'B'), ('all', b == 'B'), ('ea', a == b == 'B'),
                             ('early_u', a == 'U'), ('all_u', b == 'U')):
            c[field] += n*event
    return expected


def summarize(rows, subsets):
    expected = expected_rows()
    cells = {}
    sizes = {k: Counter() for k in (2, 3, 4)}
    for (row, flag, k), c in keyed(rows, KEYS, FIELDS):
        require((row, flag) in expected and k in sizes)
        m = c['count']
        require((k+4)*m <= c['pairs'] <= (k+8)*m)
        require((k-1)*m <= c['early_s'] <= 3*m)
        require((k-1)*m <= c['late_s'] <= c['span_s']-c['pairs']+k*m)
        require(c['pairs']-m <= c['span_s'] <= 11*m)
        require(c['early_s']+c['late_s']+c['pairs']-(2*k-1)*m <= c['span_s'])
        for rule in RULES:
            require(c[rule]+c[rule+'_u'] <= m)
        for pair, (a, b) in JOINT.items():
            require(max(0, c[a]+c[b]-m) <= c[pair] <= min(c[a], c[b]))
        c['fixed_pairs'] = k*m
        cells[row, flag, k] = c
        sizes[k].update(c)
    by_passage = []
    for row in range(1, 10):
        by_passage.append(sum((c for (i, _, _), c in cells.items() if i == row), Counter()))
    for key, check in expected.items():
        total = sum((c for t, c in cells.items() if t[:2] == key), Counter())
        require(all(total[f] == check[f] for f in check))
    all_rows = sum(by_passage, Counter())
    quiet = sum((c for (_, flag, _), c in cells.items() if not flag), Counter())
    subset_counts = {k: Counter() for k in sizes}
    for (k, n), c in keyed(subsets, ('k', 'n'), SUBSETS):
        require(k in sizes and k+4 <= n <= k+8)
        m, p = c['count'], comb(n-2, k-2)
        require(c['trials'] == m*p and c['unavailable']+c['success'] <= m*p)
        require(c['always']+c['some']+c['never'] == m)
        require(c['always'] <= c['spread'] <= m-c['never'])
        require(c['always']*p+c['some'] <= c['success'] <= c['always']*p+c['some']*(p-1))
        require(c['spread'] <= c['success'] <= c['trials']-m+c['spread'])
        c['weighted'] = Fraction(c['success'], p)
        c['pairs'] = m*n
        subset_counts[k].update(c)
    for k, s in sizes.items():
        require(s['count'] and all(s[f] == subset_counts[k][f] for f in ('count', 'pairs', 'spread')))
        require(s['spread_u'] <= subset_counts[k]['unavailable'])
    return all_rows, quiet, sizes, by_passage, sum(subset_counts.values(), Counter())


def percent(c, key):
    return Fraction(100*c[key], c['count'])


def sensitivity(groups):
    def difference(c):
        return percent(c, 'spread')-percent(c, 'early')
    avg = sum(map(difference, groups))/len(groups)
    omit = [difference(sum(groups[:i]+groups[i+1:], Counter())) for i in range(len(groups))]
    return avg, min(omit), max(omit), sum(difference(c) > 0 for c in groups)


def lines(data):
    all_rows, quiet, sizes, groups, _ = data
    for name, c in [('Complete', all_rows), ('Quiet', quiet), ('Warned', all_rows-quiet)]:
        for r in RULES:
            n = c['count']
            pairs = c['pairs'] if r == 'all' else c['fixed_pairs']
            span = c[r+'_s'] if r in ('early', 'late') else c['span_s']
            yield (f"| {name} | {r.title()} | {n:,} | {pairs/n:.2f} | {span/n:.2f} | "
                   f"{c[r]:,} | {c[r+'_u']} | {float(percent(c, r)):.2f} |")
    for label, c in [('Complete', all_rows), ('Quiet', quiet), ('Warned', all_rows-quiet)]:
        for key, (a, b) in JOINT.items():
            if key == 'ea':
                continue
            delta = percent(c, b)-percent(c, a)
            yield (f"| {label} | {b.title()} − {a.title()} | {c[b]-c[key]:,} | {c[a]-c[key]:,} | "
                   f"{float(delta):+.2f} |")
    for label, c in [(f'k = {k}', sizes[k]) for k in sizes]+list(enumerate(groups, 1)):
        numbers = ' | '.join(f'{c[key]:,}' for key in ('count', *RULES))
        diff = percent(c, 'spread')-percent(c, 'early')
        yield f'| {label} | {numbers} | {float(diff):+.2f} |'


def report(rows, choices):
    data = summarize(rows, choices)
    print(*lines(data), sep='\n')
    print('Equal, omit low/high, positive', *(round(float(a), 2) for a in sensitivity(data[3])))
    alternative = data[-1]
    print('Endpoint selections', dict(alternative))
    print('Weighted percent', float(percent(alternative, 'weighted')))


if __name__ == '__main__':
    report(read(TABLE), read(CHOICES))
