"""Reconstruct reversed lateral shifts from existing archives, retaining only frequencies."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .projection_frame_support_study import unpack
from .projection_vector_first_study import checked_archives, prefix, verify_slots
from .projection_vector_reversal import KEYS, TABLE, TIMES, read, report, require
from .projection_vector_schedule_study import windows
from .projection_vector_sign_study import cases


def paired(values, axis, shift):
    """Check two separate fits against the unshifted projection on a single axis."""
    base, right, left = values
    require(all(x.shape == axis.shape == shift.shape == (len(base), 2) for x in values))
    np.testing.assert_allclose(np.linalg.norm(axis, axis=1), 1., atol=1e-10, rtol=0.)
    h = (axis*shift).sum(1)
    require(np.isfinite(h).all() and (h > 0).all())
    valid = np.isfinite(base).all(1)
    for x, v in zip(values, (0, 1, -1), strict=True):
        require(np.isnan(x[~valid]).all() and np.isfinite(x[valid]).all())
        np.testing.assert_allclose(x[valid], (base+v*shift)[valid], atol=1e-6, rtol=0.)
    e, a, b = [(axis*x).sum(1) for x in values]
    pos, neg = a > 0, b < 0
    require(np.array_equal(pos, e > -h) and np.array_equal(neg, e < h))
    require(np.array_equal(pos | neg, valid))
    require(np.array_equal(pos & neg, np.abs(e) < h))
    return np.where(~valid, 'U', np.where(pos & neg, 'B', np.where(pos, 'R', 'L')))


def evaluate(b, distances, keep, codes, targets):
    """Each displaced fit sees only its own distances through the specified cutoff."""
    control, right, left = codes
    n = len(right)
    require(b.shape == (n, 12, 2) and keep.shape == (n, 12) and len(control) == len(left) == n)
    require(all(np.array_equal(keep, np.isfinite(z)) for z in distances))
    first = np.array([s.find('W') for s in right])
    require(np.array_equal(first, [s.find('W') for s in left]))
    usable = keep.reshape(n, 3, 4).sum(2) >= 2
    for stream in codes:
        require(all(len(s) == 3 and set(s) <= set('XSWQ') for s in stream))
        require(np.array_equal(usable, [[v in 'WQ' for v in s] for s in stream]))
    require(np.array_equal(first >= 0, usable.any(1)))
    full = usable.all(1)
    require((first[full] == 0).all())
    course = np.full((n, 3), '-', dtype='U1')
    normal = np.full(n, '-', dtype='U1')
    for j in range(3):
        at = np.flatnonzero(full | (first == j))
        if not len(at):
            continue
        k = 4*(j+1)
        use, rays = keep[at, :k], b[at, :k]
        require((use[:, -4:].sum(1) >= 2).all())
        fits = [prefix(rays, z[at, :k], use, j+1) for z in distances]
        # Check the held-out shift on every included pair, including isolated pairs.
        h = targets[at, j]
        np.testing.assert_allclose(np.linalg.norm(h, axis=1), 25., atol=1e-8, rtol=0.)
        delta = rays[..., 1]*h[:, None, 0]-rays[..., 0]*h[:, None, 1]
        for sign, z in zip((1, -1), distances[1:], strict=True):
            np.testing.assert_allclose((z[at, :k]-distances[0][at, :k])[use],
                                       sign*delta[use], atol=1e-8, rtol=0.)
        course[at, j] = paired(fits, h/25, h)
        taking = first[at] == j
        if taking.any():
            total = np.where(use[..., None], rays, 0.).sum(1)[taking]
            length = np.linalg.norm(total, axis=1)
            require((length > 0).all())
            axis = total[:, ::-1]*[-1., 1.]/length[:, None]
            normal[at[taking]] = paired([x[taking] for x in fits], axis, h[taking])
    out = Counter()
    for i, t in enumerate(first):
        coverage = 'full' if full[i] else 'partial' if t >= 0 else 'empty'
        path = ''.join(course[i]) if full[i] else course[i, t] if t >= 0 else '-'
        out[coverage, int('W' in control[i]), TIMES[t] if t >= 0 else 'unusable',
            str(normal[i]), str(path)] += 1
    return out


def inputs(origin, blocks, vectors, bearings, view):
    """Verify masks, original warnings and constant shifts before comparing fit schedules."""
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    b = unpack(raw, '<f8', 96, 12, 2)
    clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
    distances, codes = [], []
    for axis, m in (('control', 0), ('right', 25), ('right', -25)):
        key = view, axis, m
        masks, ends, _ = cases(origin, blocks, vectors, view, axis, m)
        if not m:
            base = masks
            keep = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
            verify_slots(unpack(slots, '<i2', 96, 12), keep)
            valid = keep.reshape(96, 3, 4).sum(2) >= 2
            full = valid.all(1)
        require(np.array_equal(masks, base))
        bits, raw = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(bits, 'u1', 96, 3)))
        z = unpack(raw, '<f8', 96, 12)
        distances.append(z)
        if full.any():
            np.testing.assert_allclose(prefix(b[full], z[full], keep[full], 3),
                                       ends[:, :2], atol=1e-6, rtol=0.)
        delta, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        codes.append(windows(masks, unpack(delta, '<f8', 96, 3, 2)))
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        values = unpack(data, '<f8', 96, 4, 7)[:, :3]
        require((values[:, :, 6][valid] < 1e-6).all())
        shift = values[:, :, 4:6]
        if m > 0:
            targets = shift
            np.testing.assert_allclose(shift[full], np.broadcast_to(shift[full, :1], shift[full].shape),
                                       atol=1e-8, rtol=0.)
        elif m < 0:
            np.testing.assert_allclose(shift[valid], -targets[valid], atol=1e-8, rtol=0.)
        else:
            require((shift[valid] == 0).all())
    return b, distances, keep, codes, targets


def visit(origin, blocks, vectors, bearings, view):
    return evaluate(*inputs(origin, blocks, vectors, bearings, view))


def reconstruct(root):
    counts = defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            counts[passage].update(visit(*dbs, view))
    groups = read('projection_vector_ellipse_groups')
    positions = {(int(r['scheduled']), int(r['control_warn'])): i for i, r in enumerate(groups, 1)}
    require(len(positions) == len(counts) == 9)
    rows = []
    for c in counts.values():
        idx = positions[sum(c.values()), sum(n*k[1] for k, n in c.items())]
        for k, n in c.items():
            rows.append(dict(zip(KEYS, (idx, *k), strict=True), encounters=n))
    return sorted(rows, key=lambda row: tuple(row[k] for k in KEYS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh file for aggregate frequencies')
    args = parser.parse_args()
    rows = reconstruct(args.archives)
    report(rows)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=(*KEYS, 'encounters'), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        require(read(TABLE) == [{k: str(v) for k, v in r.items()} for r in rows])


if __name__ == '__main__':
    main()
