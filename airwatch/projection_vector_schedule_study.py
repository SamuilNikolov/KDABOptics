"""Reconstruct the first displacement estimate in each stream, including partial encounters."""
import argparse
from collections import Counter, defaultdict
import csv
from math import hypot
from pathlib import Path

import numpy as np

from .projection_frame_support_study import unpack
from .projection_vector_first_study import checked_archives, prefix, score, verify_slots
from .projection_vector_schedule import (ARMS, GROUP_KEYS, GROUPS, KEYS, TABLE, group_values, read,
                                         report, require)
from .projection_vector_sign_study import cases


def windows(masks, scores):
    """Code each four-receipt block independently. X and S carry no decision."""
    require(masks.ndim == 2 and masks.shape[1] == 3 and masks.dtype == np.uint8 and masks.max() <= 15)
    require(scores.shape == (*masks.shape, 2))
    sizes = np.array([m.bit_count() for m in range(16)])[masks]
    valid = sizes >= 2
    require(np.isfinite(scores[valid]).all() and np.isnan(scores[~valid]).all())
    return [''.join(('X' if n == 0 else 'S') if n < 2 else ('W' if hypot(*s) >= 5 else 'Q')
                    for n, s in zip(ns, row, strict=True))
            for ns, row in zip(sizes, scores, strict=True)]


def estimates(codes, b, z, keep):
    """Trigger on this stream alone. The solver receives only rows through its first warning."""
    n = len(codes)
    require(keep.shape == z.shape == (n, 12) and b.shape == (n, 12, 2))
    require(np.array_equal(keep, np.isfinite(z)))
    first = np.array([s.find('W') for s in codes])
    usable = keep.reshape(n, 3, 4).sum(-1) >= 2
    screened = keep & usable.repeat(4, axis=1)
    output = np.full((n, 2, 2), np.nan)
    for j in range(3):
        at = np.flatnonzero(first == j)
        if not len(at):
            continue
        require(usable[at, j].all())
        k = (j+1)*4
        for col, mask in enumerate((keep, screened)):
            output[at, col] = prefix(b[at, :k], z[at, :k], mask[at, :k], j+1)
    return first, output


def evaluate(first, fitted, truth):
    """Only scoring sees the target shift in the first warned block."""
    use = np.flatnonzero(first >= 0)
    signs = ['--']*len(first)
    if len(use):
        shift = truth[use, first[use]]
        np.testing.assert_allclose(np.linalg.norm(shift, axis=1), 25, atol=1e-8, rtol=0)
        pair = [score(fitted[use, col], shift) for col in (0, 1)]
        for idx, a, b in zip(use, *pair, strict=True):
            signs[idx] = str(a+b)
    return signs


def visit(origin, blocks, vectors, bearings, view):
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    b = unpack(raw, '<f8', 96, 12, 2)
    streams, outcomes = [], []
    original = None
    for axis, m in ARMS:
        key = view, axis, m
        clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
        masks, _, _ = cases(origin, blocks, vectors, view, axis, m)
        if original is None:
            original = masks
        require(np.array_equal(masks, original))
        present = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
        verify_slots(unpack(slots, '<i2', 96, 12), present)
        raw, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        code = windows(masks, unpack(raw, '<f8', 96, 3, 2))
        streams.append(code)
        if not m:
            continue
        mask, z = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(mask, 'u1', 96, 3)))
        first, fitted = estimates(code, b, unpack(z, '<f8', 96, 12), present)
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        outcomes.append(evaluate(first, fitted, unpack(data, '<f8', 96, 4, 7)[:, :3, 4:6]))
    return Counter(zip(*streams, *outcomes, strict=True))


def reconstruct(root):
    counts, groups = Counter(), defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            freq = visit(*dbs, view)
            counts.update(freq)
            for key, n in freq.items():
                for label, x in zip(GROUP_KEYS, group_values(*key), strict=True):
                    groups[passage][label] += x*n
    rows = [dict(zip(KEYS, key, strict=True), encounters=n) for key, n in sorted(counts.items())]
    totals = sorted(tuple(c[k] for k in GROUP_KEYS) for c in groups.values())
    return rows, [dict(zip(GROUP_KEYS, row, strict=True)) for row in totals]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh directory for aggregate counts')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    report(*data)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, GROUPS), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            require(read(name) == [{k: str(v) for k, v in row.items()} for row in rows])


if __name__ == '__main__':
    main()
