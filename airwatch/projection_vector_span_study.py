"""Replay a single recording at a time. No individual fits or report masks are exported."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .projection_vector import fit
from .projection_vector_first_study import checked_archives
from .projection_vector_reversal_study import inputs, paired
from .projection_vector_span import (CHOICES, FIELDS, JOINT, KEYS, RULES, SUBSETS, TABLE,
                                     anchored, read, report, require, select)


def refit(b, distances, keep, h, rows):
    """Solve each stream separately, supplying the imposed direction only for scoring."""
    idx = np.array([i for i, _ in rows])
    masks = np.zeros((len(idx), 12), dtype=bool)
    for r, (_, slots) in enumerate(rows):
        masks[r, list(slots)] = True
    require(not (masks & ~keep[idx]).any())
    values = [fit(b[idx], z[idx], masks)[:, :2] for z in distances]
    return paired(values, h[idx]/25., h[idx])


def visit(data, cells, choices):
    b, distances, keep, (control, right, left), targets = data
    require(len(distances) == 3 and all(np.array_equal(keep, np.isfinite(z)) for z in distances))
    full = keep.reshape(-1, 3, 4).sum(2).min(1) >= 2
    indices = np.flatnonzero(full)
    if not len(indices):
        return
    h = targets[:, 0]
    np.testing.assert_allclose(np.linalg.norm(h[indices], axis=1), 25, atol=1e-8, rtol=0.)
    for sign, z in zip((1, -1), distances[1:], strict=True):
        delta = (b[..., 1]*h[:, None, 0]-b[..., 0]*h[:, None, 1])*sign
        valid = keep & full[:, None]
        np.testing.assert_allclose((z-distances[0])[valid], delta[valid], atol=1e-8, rtol=0.)
    rows, plans = [], []
    for i in indices:
        require(right[i][0] == left[i][0] == 'W' and set(control[i]) <= set('QW'))
        times = tuple(np.flatnonzero(keep[i]).tolist())
        picks = select(times)
        sets = anchored(times)
        start = len(rows)
        rows.extend((i, t) for t in sets)
        end = len(rows)
        rows.extend((i, picks[r]) for r in ('early', 'late', 'all'))
        plans.append((int('W' in control[i]), picks, start, end, start+sets.index(picks['spread'])))
    statuses = refit(b, distances, keep, h, rows)
    for flag, picks, start, end, spread in plans:
        k, n = len(picks['early']), len(picks['all'])
        c = cells[flag, k]
        c.update(count=1, pairs=n)
        codes = dict(zip(RULES, statuses[[end, spread, end+1, end+2]], strict=True))
        for r, s in codes.items():
            c[r] += int(s == 'B')
            c[r+'_u'] += int(s == 'U')
        for r in ('early', 'late', 'all'):
            field = 'span_s' if r == 'all' else r+'_s'
            c[field] += picks[r][-1]-picks[r][0]
        for field, (a, b_) in JOINT.items():
            c[field] += int(codes[a] == codes[b_] == 'B')
        alternative = statuses[start:end]
        size = len(alternative)
        good = int(np.sum(alternative == 'B'))
        choices[k, n].update(count=1, spread=int(codes['spread'] == 'B'), trials=size, success=good,
                             unavailable=int(np.sum(alternative == 'U')), always=int(good == size),
                             some=int(0 < good < size), never=int(not good))


def aggregate(cells, keys, fields):
    return [dict(zip(keys, key, strict=True), **{f: c[f] for f in fields})
            for key, c in sorted(cells.items())]


def reconstruct(root):
    by_passage = defaultdict(lambda: defaultdict(Counter))
    support, choices = defaultdict(Counter), defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            data = inputs(*dbs, view)
            control = data[3][0]
            support[passage].update(n=len(control), warned=sum('W' in s for s in control))
            visit(data, by_passage[passage], choices)
    positions = {(int(r['scheduled']), int(r['control_warn'])): i for i, r in
                 enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(by_passage) == 9)
    cells = {}
    for passage, counts in by_passage.items():
        s = support[passage]
        i = positions[s['n'], s['warned']]
        for key, c in counts.items():
            require((i, *key) not in cells)
            cells[(i, *key)] = c
    return aggregate(cells, KEYS, FIELDS), aggregate(choices, ('k', 'n'), SUBSETS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh output directory for aggregate counts')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    report(*data)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, CHOICES), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            require(read(name) == [{k: str(v) for k, v in r.items()} for r in rows])


if __name__ == '__main__':
    main()
