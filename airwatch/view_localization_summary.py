"""Reconcile aggregate image-error limits and recalculate omissions without NumPy."""
from collections import Counter
from fractions import Fraction
from itertools import product

from .projection_frame_support import read
from .view_localization import RADII, Window, require


TABLE = 'view_localization'
CONDITIONS = ('nominal', 'late100')
PATHS = range(1, 11)
VIEWS = ('near', 'oblique')
BUDGETS = tuple(int(100*r) for r in RADII)
FIELDS = ('scheduled', 'supported', *Window._fields)


def checked(row, previous):
    require(set(row) == {'condition', 'path', 'view', 'radius_x100', *FIELDS})
    c = Counter({k: int(row[k]) for k in FIELDS})
    require(all(v >= 0 and str(v) == str(row[k]) for k, v in c.items()))
    n = c['supported']
    require(0 < n <= c['scheduled'] == 288)
    for k in ('control', 'new'):
        low, high = k+'_always', k+'_possible'
        require(c[low] <= c[k] <= c[high] <= n)
        if previous is None:
            require(c[low] == c[high])
        else:
            require(c[k] == previous[k] and previous[low] >= c[low] and previous[high] <= c[high])
    require(c['control']+c['new'] <= n and c['control_possible']+c['new_always'] <= n)
    require(c['new_possible'] <= c['separate_possible'] <= n-c['control_always'])
    if previous is None:
        require(c['new'] == c['separate_possible'])
    else:
        require(previous['separate_possible'] <= c['separate_possible'])
    return c


def percentage(value, paths=10):
    return Fraction(100*value, paths*288)


def omission(values, groups):
    """Omit each complete path or both paths assigned to one aircraft type."""
    require(len(values) == 10 and groups in (5, 10))
    kept = [[v for i, v in enumerate(values) if i % groups != g] for g in range(groups)]
    limits = [percentage(sum(subset), len(subset)) for subset in kept]
    return min(limits), max(limits)


def summarize(rows):
    by_key, support = {}, {}
    for row in rows:
        key = (row['condition'], int(row['path']), row['view'], int(row['radius_x100']))
        require(key not in by_key)
        by_key[key] = row
    require(set(by_key) == set(product(CONDITIONS, PATHS, VIEWS, BUDGETS)))
    data = {}
    for timing, path, site in product(CONDITIONS, PATHS, VIEWS):
        previous = None
        for radius in BUDGETS:
            key = timing, path, site, radius
            cell = checked(by_key[key], previous)
            require(support.setdefault(path, cell['supported']) == cell['supported'])
            data[key] = previous = cell
    require(sum(support.values()) == 2843)
    result = {}
    for timing, radius in product(CONDITIONS, BUDGETS):
        near, oblique = [[data[timing, i, v, radius] for i in PATHS] for v in VIEWS]
        lower = tuple(b['new_always']-a['new_possible'] for a, b in zip(near, oblique))
        upper = tuple(b['new_possible']-a['new_always'] for a, b in zip(near, oblique))
        result[timing, radius] = dict(near=sum(near, Counter()), oblique=sum(oblique, Counter()),
                                      lower=lower, upper=upper, low=percentage(sum(lower)),
                                      high=percentage(sum(upper)), positive=sum(v > 0 for v in lower),
                                      omit_path=omission(lower, 10), omit_type=omission(lower, 5))
    remaining = set(product(CONDITIONS, VIEWS))
    for row in read('view_geometry'):
        if (row['condition'] in CONDITIONS and row['axis'] == 'along' and row['shift_m'] == '25'):
            key = row['condition'], row['view']
            require(key in remaining)
            remaining.remove(key)
            c = result[row['condition'], 0][row['view']]
            for field, column in (('new', 'new'), ('control', 'control_warning'),
                                  ('scheduled', 'scheduled'), ('supported', 'paired')):
                require(c[field] == int(row[column]))
    require(not remaining)
    return result


def line(radius, entry):
    cells = [f'{radius/100:.2f}']
    for site in VIEWS:
        counts = entry[site]
        for k in ('control', 'new'):
            cells.append(f"{counts[k+'_always']:,}–{counts[k+'_possible']:,}")
        cells.append(str(counts['separate_possible']-counts['new_possible']))
    cells.extend(format(float(entry[k]), '.2f').replace('-', '−') for k in ('low', 'high'))
    cells.append(str(entry['positive']))
    return '| '+' | '.join(cells)+' |'


if __name__ == '__main__':
    for (condition, radius), entry in summarize(read(TABLE)).items():
        if not radius:
            print(condition)
        print(line(radius, entry))
        if radius == 100:
            print('Lower counts by path', entry['lower'])
            for k in ('omit_path', 'omit_type'):
                print(k, *(f'{float(v):.2f}' for v in entry[k]))
