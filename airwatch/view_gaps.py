"""Aggregate limits for missing image requests shared by repeated histories."""
from collections import Counter
from itertools import product

from . import view_localization_summary as base
from .projection_frame_support import read


TABLE = 'view_gaps'
AGES, PATHS, VIEWS = base.CONDITIONS, base.PATHS, base.VIEWS
GAPS, RADII = (0, 1, 2), (0, 1)
MEASURES = ('usable', 'control', 'new')
LIMITS = tuple(k+'_'+s for k in MEASURES for s in ('lo', 'hi'))
KEYS = ('condition', 'path', 'view', 'radius', 'gaps')


def require(ok):
    if not ok:
        raise ValueError('inconsistent shared image gaps')


def masks(gaps):
    """Set bits mark absent observations, least significant bit first."""
    require(type(gaps) is int and gaps in GAPS)
    return tuple(m for m in range(16) if m.bit_count() <= gaps)


def limits(totals, gaps):
    """A mask is chosen once per block after summing over histories."""
    eligible = masks(gaps)
    require(set(totals) == set(masks(2)))
    result, choices = Counter(), {}
    for key in LIMITS:
        extreme = min if key.endswith('_lo') else max
        chosen = []
        for b in range(3):
            m = extreme(eligible, key=lambda a: totals[a][b][key])
            chosen.append(m)
            result[key] += totals[m][b][key]
        choices[key] = tuple(chosen)
    return result, choices


def nested(tight, wide):
    for k in MEASURES:
        require(wide[k+'_lo'] <= tight[k+'_lo'] <= tight[k+'_hi'] <= wide[k+'_hi'])


def checked(rows):
    parents = read(base.TABLE)
    base.summarize(parents)
    original = {(r['condition'], int(r['path']), r['view'], int(r['radius_x100'])//100): r
                for r in parents if r['radius_x100'] in ('0', '100')}
    cells = {}
    for row in rows:
        require(set(row) == {*KEYS, 'scheduled', *LIMITS})
        key = (row['condition'], int(row['path']), row['view'], int(row['radius']), int(row['gaps']))
        require(key not in cells and tuple(map(str, key)) == tuple(str(row[k]) for k in KEYS))
        c = Counter({k: int(row[k]) for k in ('scheduled', *LIMITS)})
        require(all(v >= 0 and str(v) == str(row[k]) for k, v in c.items()))
        require(c['scheduled'] == 288 and c['usable_hi'] <= c['scheduled'])
        require(c['new_lo']+c['control_lo'] <= c['usable_lo'])
        require(c['new_lo']+c['control_hi'] <= c['usable_hi'])
        require(c['new_hi']+c['control_lo'] <= c['usable_hi'])
        nested(c, c)
        cells[key] = c
    require(set(cells) == set(product(AGES, PATHS, VIEWS, RADII, GAPS)))
    coverage = {}
    for key, c in cells.items():
        age, path, site, radius, gaps = key
        parent = original[age, path, site, radius]
        require(c['usable_hi'] == int(parent['supported']))
        require(coverage.setdefault((path, gaps), c['usable_lo']) == c['usable_lo'])
        if gaps:
            nested(cells[age, path, site, radius, gaps-1], c)
        else:
            require(c['usable_lo'] == c['usable_hi'])
            for k in ('control', 'new'):
                require(c[k+'_lo'] == int(parent[k+'_always']))
                require(c[k+'_hi'] == int(parent[k+'_possible']))
        if radius:
            nested(cells[age, path, site, 0, gaps], c)
    return cells


def summarize(rows):
    cells = checked(rows)
    results = {}
    for age, radius, gaps in product(AGES, RADII, GAPS):
        near, oblique = [[cells[age, i, v, radius, gaps] for i in PATHS] for v in VIEWS]
        entry = dict(near=sum(near, Counter()), oblique=sum(oblique, Counter()))
        for side, other in [('lo', 'hi'), ('hi', 'lo')]:
            values = tuple(b['new_'+side]-a['new_'+other] for a, b in zip(near, oblique, strict=True))
            entry[side] = base.percentage(sum(values))
            entry[side+'_counts'] = values
            entry[side+'_path'] = base.omission(values, 10)
            entry[side+'_type'] = base.omission(values, 5)
        entry['positive'] = sum(n > 0 for n in entry['lo_counts'])
        require(entry['lo'] <= entry['hi'])
        results[age, radius, gaps] = entry
    return results


def display(n):
    return f'{float(n):.2f}'.replace('-', '−')


def span(a, b):
    return a if a == b else f'{a} to {b}'


def count(c, k):
    return span(f"{c[k+'_lo']:,}", f"{c[k+'_hi']:,}")


def lines(key, entry):
    age, radius, gaps = key
    start = ['0' if age == 'nominal' else '100', str(radius), str(gaps)]
    counts = [count(entry['near'], 'usable')]
    for v in VIEWS:
        counts.extend(count(entry[v], k) for k in ('control', 'new'))
    counts.extend([display(entry['lo']), display(entry['hi']), str(entry['positive'])])
    omit = [span(*map(display, entry[side+'_'+unit]))
            for unit in ('path', 'type') for side in ('lo', 'hi')]
    return tuple('| '+' | '.join(start+x)+' |' for x in (counts, omit))


if __name__ == '__main__':
    data = summarize(read(TABLE))
    for title, table in zip(('Counts and differences', 'Omission ranges'),
                            zip(*(lines(k, v) for k, v in data.items()), strict=True), strict=True):
        print(title, *table, sep='\n')
