"""Paired first-warning fits on measured and substitute image points, from counts only."""
from collections import Counter
from itertools import product

from . import projection_vector_ellipse as prior
from .projection_vector_ellipse import ARMS, frequency, read
from .projection_vector_schedule import TABLE as SCHEDULE


TABLE = 'projection_vector_overlap'
GROUPS = TABLE+'_groups'
USES = TABLE+'_uses'
SETS = ('selected', 'remaining')
KEYS = ('subset', *(arm+'_'+field for arm in ARMS for field in ('first', 'fit', 'ref', 'block')))
SUMMARY = ('subset', 'triples', 'recordings', 'histories', 'max_per_recording')
TIMES = ('6', '10', '14')
EVENTS = ('out', 'below', 'below')
COMBINATIONS = tuple(product((0, 1), repeat=3))


def require(ok):
    if not ok:
        raise ValueError('inconsistent matched image-point counts')


def label(code):
    """Classify a fit independently of whether that block still warns."""
    return {'X00': 'in', 'X11': 'out', 'P': 'above', 'N': 'below', 'Z': 'zero', '-': 'missing'}[
        code if code.startswith('X') else code[0]]


def flags(key):
    return tuple(int(key[i] == event) for i, event in zip((1, 5, 9), EVENTS, strict=True))


def validation(key):
    require(len(key) == 12)
    at = {}
    for j in (0, 4, 8):
        first, fit, ref, block = key[j:j+4]
        if first in ('quiet', 'unusable'):
            require(fit == ref == block == '-')
        else:
            require(first in TIMES and block in ('W', 'Q'))
            valid = {'in', 'out'} if j == 0 else {'above', 'below', 'zero'}
            require(fit in valid and ref in valid | {'missing'})
            # At equal cutoffs all streams have the same bearing design and rank.
            require(at.setdefault(first, ref == 'missing') == (ref == 'missing'))
    require(len({t == 'unusable' for t in key[::4]}) == 1)
    if key[8] != 'unusable':
        require(key[8] in TIMES)
        require(all(int(t) >= int(key[8]) for t in key[::4] if t in TIMES))


def reuse(rows, cells):
    """Exposure multiplicities for triple events with coincident cutoffs only."""
    same = sum(c['same'] for c in cells.values())
    windows = sum((1+i)*c['triple_time', t, t, t] for i, t in enumerate(TIMES) for c in cells.values())
    seen = set()
    totals = Counter()
    for row in rows:
        require(set(row) == {'prefix_uses', 'block_uses', 'exposures'})
        a, b, n = (frequency(row[k]) for k in ('prefix_uses', 'block_uses', 'exposures'))
        require(0 <= b <= a <= same and a > 0 and n > 0 and (a, b) not in seen)
        seen.add((a, b))
        totals.update(prefix=a*n, block=b*n, exposures=n, block_exposures=n*(b > 0))
        totals['maximum'] = max(totals['maximum'], a)
    require(2*same <= totals['block'] <= 4*same)
    require(0 <= totals['prefix']-totals['block'] <= 4*(windows-same))
    return totals


def original():
    """Reconstruct the strata and cutoff-specific margins from the earlier tables."""
    table = read(prior.TABLE)
    groups, sums = prior.passages(read(prior.GROUPS), prior.totals(table))
    selected, = (g for g in groups if g[8] == g[10] == g[12] == 96)
    margins = Counter()
    for row in table:
        first = row['first']
        fit = label(row['correlated']) if first in TIMES else '-'
        margins[row['stream'], first, fit] += frequency(row['encounters'])
    return (selected, tuple(a-b for a, b in zip(sums, selected, strict=True))), margins


def accumulate(c, key, n):
    validation(key)
    events = flags(key)
    c[events] += n
    c['scheduled'] += n
    triple = all(events)
    if triple:
        c['same'] += n*(len(set(key[::4])) == 1)
        c['triple_control_quiet'] += n*(key[3] == 'Q')
        c['triple_time', *key[::4]] += n
        if 'missing' in key[2::4]:
            c['triple_missing'] += n
        else:
            stayed = sum(x == y for x, y in zip(EVENTS, key[2::4], strict=True))
            c['persist', stayed] += n
    for j, arm in enumerate(ARMS):
        first, fit, ref, block = key[4*j:4*j+4]
        c[arm, first, fit] += n
        if first not in TIMES:
            c[arm, first] += n
            continue
        c[arm, 'warn'] += n
        c[arm, 'block', block] += n
        c[arm, 'measured', fit] += n
        c[arm, 'substitute', ref] += n
        c[arm, 'pair', fit, ref, block] += n
        if ref == 'missing':
            c[arm, 'missing', fit] += n
        elif fit != ref:
            c[arm, 'lost', fit] += n
            c[arm, 'gained', ref] += n
        if triple:
            c[arm, 'triple', ref, block] += n


def summarize(rows, summaries):
    groups, expected = original()
    cells = {g: Counter() for g in SETS}
    found, timings, seen = Counter(), Counter(), set()
    for row in rows:
        require(set(row) == {*KEYS, 'encounters'})
        n = frequency(row['encounters'])
        group, *key = (row[k] for k in KEYS)
        unique = group, *key
        require(n > 0 and group in cells and unique not in seen)
        seen.add(unique)
        accumulate(cells[group], key, n)
        timings[tuple(key[::4])] += n
        for j, arm in enumerate(ARMS):
            found[arm, key[4*j], key[4*j+1]] += n
    require(found == expected)
    tied = Counter()
    for row in read(SCHEDULE):
        tied[tuple(prior.cutoff(row[a]) for a in ARMS)] += frequency(row['encounters'])
    require(timings == tied)
    require(len(summaries) == len(SETS) and {r['subset'] for r in summaries} == set(SETS))
    for group, g in zip(SETS, groups, strict=True):
        c = cells[group]
        require(c['scheduled'] == g[0])
        require([c[a, 'warn'] for a in ARMS] == [g[7], g[3], g[5]])
        require([c['control', 'measured', 'out'], c['forward', 'measured', 'above'],
                 c['forward', 'measured', 'below'], c['right', 'measured', 'above'],
                 c['right', 'measured', 'below']] == list(g[8:13]))
        s, = (r for r in summaries if r['subset'] == group)
        require(set(s) == set(SUMMARY))
        t, rec, histories, peak = (frequency(s[k]) for k in SUMMARY[1:])
        require(t == c[1, 1, 1] == sum(c['persist', j] for j in range(4))+c['triple_missing'])
        if t:
            require(1 <= rec <= min(t, g[0]//96) and peak+rec-1 <= t <= peak*rec)
            require(1 <= peak <= min(96, histories) and histories <= min(t, 96*(1 if group == SETS[0] else 8)))
        else:
            require(rec == histories == peak == 0)
        c.update(recordings=rec, histories=histories, peak=peak)
    return cells


def report(rows, summaries, uses):
    cells = summarize(rows, summaries)
    print('Coincident triple events, paired observations counted once', dict(reuse(uses, cells)))
    for group, c in cells.items():
        print(group, 'control out/forward below/right below', {k: c[k] for k in COMBINATIONS})
        print({k: c[k] for k in ('scheduled', 'same', 'triple_control_quiet', 'triple_missing',
                                 'recordings', 'histories', 'peak')})
        print('Persistent classifications, 0 to 3', [c['persist', i] for i in range(4)])
        print('Triple cutoffs', {k[1:]: v for k, v in c.items() if isinstance(k, tuple) and k[0] == 'triple_time'})
        for arm in ARMS:
            print(arm, 'unusable, quiet, warned, block still warns, missing fits',
                  c[arm, 'unusable'], c[arm, 'quiet'], c[arm, 'warn'], c[arm, 'block', 'W'],
                  c[arm, 'substitute', 'missing'])
            for event in (('out',) if arm == 'control' else ('above', 'below')):
                print(event, 'measured, lost, gained, substitute',
                      *(c[arm, k, event] for k in ('measured', 'lost', 'gained', 'substitute')))
            print('Triple substitute, same block', {k[2:]: v for k, v in c.items()
                                                   if isinstance(k, tuple) and k[:2] == (arm, 'triple')})


if __name__ == '__main__':
    report(read(TABLE), read(GROUPS), read(USES))
