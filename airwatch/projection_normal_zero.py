"""Is the measured bearing-normal component closer than a constant zero on the same warnings?"""
from collections import Counter

from . import projection_normal as prior
from .projection_normal import ARMS, band, frequency, read


TABLE = 'projection_normal_zero'
KEYS = ('row', 'stream', 'scalar', 'zero', 'closer')


def require(ok):
    if not ok:
        raise ValueError('inconsistent paired zero comparison')


def comparison(error, target):
    """Use unrounded errors. An exact tie gets its own category."""
    a, b = abs(error), abs(target)
    result = 'scalar' if a < b else 'zero' if b < a else 'tie'
    return band(error), band(b), result


def summarize(rows):
    totals, original = prior.summarize(read(prior.TABLE))
    summaries = prior.verify(read(prior.SUMMARY), totals)
    cells = [{arm: Counter() for arm in ARMS} for _ in original]
    seen = set()
    for r in rows:
        require(set(r) == {*KEYS, 'encounters'})
        key = tuple(str(r[k]) for k in KEYS)
        i, arm, a, b, closer = key
        i, n = frequency(i)-1, frequency(r['encounters'])
        require(0 <= i < len(original) and arm in ARMS and key not in seen and n > 0)
        seen.add(key)
        require(a in {str(k) for k in prior.BINS} and b in ('0', '1', '2', '3'))
        x, y = abs(int(a)), int(b)
        require(arm != 'control' or y == 0)
        require(closer in ('scalar', 'zero', 'tie'))
        if x != y:
            require(closer == ('scalar' if x < y else 'zero'))
        elif x == y == 0:
            require(closer == 'tie')
        c = cells[i][arm]
        c['warn'] += n
        c['signed', int(a)] += n
        c['target', y] += n
        c['within', x <= 1, y <= 1] += n
        c[closer] += n
        c['scalar_within'] += n*(x <= 1)
        c['zero_within'] += n*(y <= 1)
    for group, base in zip(cells, original, strict=True):
        for arm, c in group.items():
            require(c['warn'] == base[arm]['warn'])
            require(all(c['signed', k] == base[arm]['scalar', k] for k in prior.BINS))
        require(group['right'] == group['left'])
    result = {arm: sum((g[arm] for g in cells), Counter()) for arm in ARMS}
    for arm, c in result.items():
        low, high = prior.bounds({k: c['target', k] for k in range(4)}, .5)
        require(low-1e-6 <= summaries[arm, 'scalar']['median_abs_target_m'] <= high+1e-6)
    return result, cells


def passage_changes(groups, arm):
    changes = [g[arm]['scalar_within']-g[arm]['zero_within'] for g in groups]
    return sum(x > 0 for x in changes), changes.count(0), sum(x < 0 for x in changes)


def report(rows):
    totals, groups = summarize(rows)
    for arm, c in totals.items():
        print(arm, 'warnings, both, scalar only, zero only, neither, scalar closer, tie, zero closer',
              c['warn'], *(c['within', a, b] for a in (True, False) for b in (True, False)),
              c['scalar'], c['tie'], c['zero'])
        print('within 5 m, scalar and zero', c['scalar_within'], c['zero_within'])
        print('passages with more within 5 m, equal, fewer', passage_changes(groups, arm))


if __name__ == '__main__':
    report(read(TABLE))
