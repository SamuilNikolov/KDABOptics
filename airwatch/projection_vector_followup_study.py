"""Revisit the lateral warning using only pairs received through each scheduled check."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .projection_vector_first_study import checked_archives, prefix
from .projection_vector_followup import KEYS, TABLE, read, report, require, verify_timing
from .projection_vector_reversal_study import inputs, paired


def paths(b, distances, keep, codes, targets):
    """Fit the three streams separately. Check the known displacement after fitting."""
    control, right, left = codes
    n = len(control)
    require(b.shape == (n, 12, 2) and keep.shape == (n, 12) and targets.shape == (n, 3, 2))
    require(len(distances) == 3 and all(np.array_equal(keep, np.isfinite(z)) for z in distances))
    # These are observed equalities in the original comparison, not a rule for triggering.
    for streams in zip(control, right, left, strict=True):
        verify_timing(*streams)
    sizes = keep.reshape(n, 3, 4).sum(2)
    require(right == [''.join('W' if v >= 2 else 'S' if v else 'X' for v in ns) for ns in sizes])
    first = np.array([s.find('W') for s in right])
    out = np.full((n, 3), '-', dtype='U1')
    for j in range(3):
        at = np.flatnonzero((first >= 0) & (first <= j))
        if not len(at):
            continue
        k = 4*(j+1)
        rays, use = b[at, :k], keep[at, :k]
        values = [prefix(rays, z[at, :k], use, j+1) for z in distances]
        h = targets[at, first[at]]
        np.testing.assert_allclose(np.linalg.norm(h, axis=1), 25., atol=1e-8, rtol=0.)
        delta = rays[..., 1]*h[:, None, 0]-rays[..., 0]*h[:, None, 1]
        for sign, z in zip((1, -1), distances[1:], strict=True):
            np.testing.assert_allclose((z[at, :k]-distances[0][at, :k])[use],
                                       sign*delta[use], atol=1e-8, rtol=0.)
        out[at, j] = paired(values, h/25, h)
    return [''.join(row) for row in out]


def reconstruct(root):
    counts = defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            data = inputs(*dbs, view)
            counts[passage].update(zip(data[3][0], data[3][2], paths(*data), strict=True))
    positions = {(int(r['scheduled']), int(r['control_warn'])): i for i, r in
                 enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(counts) == 9)
    rows = []
    for group in counts.values():
        n = sum(group.values())
        w = sum(v for (code, _, _), v in group.items() if 'W' in code)
        i = positions[n, w]
        rows.extend(dict(zip(KEYS, (i, code, left, path), strict=True), encounters=v)
                    for (code, left, path), v in group.items())
    return sorted(rows, key=lambda r: tuple(r[f] for f in KEYS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='new file for aggregate frequencies')
    args = parser.parse_args()
    rows = reconstruct(args.archives)
    report(rows)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        require(read(TABLE) == [{k: str(v) for k, v in r.items()} for r in rows])


if __name__ == '__main__':
    main()
