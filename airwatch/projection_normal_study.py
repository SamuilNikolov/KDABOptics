"""Replay each first warning without supplying a course, control or injected shift to the estimator."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .distinct_study import read as archive
from .field_scale import digest
from .projection_frame_support_study import unpack
from .projection_normal import (ARMS, ESTIMATORS, KEYS, STATS, SUMMARY, TABLE, band, cutoff,
                                read, report, require)
from .projection_vector import fit
from .projection_vector_first_study import checked_archives, verify_slots
from .projection_vector_schedule_study import windows
from .projection_vector_sign_study import cases
from .report_projection import CASES
from .report_projection_study import packets
from .trial_archive import meta


def estimate(b, z, keep):
    """Fixed counterclockwise normal, concentration, scalar and projected vector in meters."""
    require(z.shape == keep.shape and b.shape == (*z.shape, 2) and z.ndim == 2)
    require(keep.dtype == bool and (keep.sum(1) >= 2).all() and np.array_equal(np.isfinite(z), keep))
    require(not np.isinf(z).any())
    total = np.where(keep[..., None], b, 0.).sum(axis=1)
    length = np.linalg.norm(total, axis=1)
    normal = np.divide(total[:, ::-1]*[-1., 1.], length[:, None],
                       out=np.full_like(total, np.nan, dtype=float), where=length[:, None] > 0)
    scalar = np.divide(-np.nansum(z, axis=1), length, out=np.full_like(length, np.nan), where=length > 0)
    vector = fit(b, z, keep)[:, :2]
    return normal, length/keep.sum(1), np.column_stack((scalar, (normal*vector).sum(axis=1)))


def measure(codes, b, z, keep):
    """Use only the pairs available at the first positive decision in each stream."""
    n = len(codes)
    require(b.shape == (n, 12, 2) and z.shape == keep.shape == (n, 12))
    first = np.array([s.find('W') for s in codes])
    for j in range(3):
        at = np.flatnonzero(first == j)
        if not len(at):
            continue
        k = 4*(j+1)
        require((keep[at, k-4:k].sum(axis=1) >= 2).all())
        yield j, at, estimate(b[at, :k], z[at, :k], keep[at, :k])


def evaluate(codes, b, z, keep, control, shifts):
    """Score only after measurement. Control estimates use the same pairs and cutoff."""
    measurements = list(measure(codes, b, z, keep))
    totals = Counter((cutoff(s), '-', '-') for s in codes if 'W' not in s)
    records = []
    for j, at, (normal, ratio, values) in measurements:
        k = 4*(j+1)
        other, _, base = estimate(b[at, :k], control[at, :k], keep[at, :k])
        np.testing.assert_array_equal(normal, other)
        target = (normal*shifts[at, j]).sum(axis=1)
        errors = values-target[:, None]
        np.testing.assert_allclose(errors[:, 0], base[:, 0], atol=1e-8, rtol=0.)
        np.testing.assert_allclose(errors[:, 1], base[:, 1], atol=1e-6, rtol=0.)
        for pair in errors:
            bins = tuple(str(band(v)) if np.isfinite(v) else 'U' for v in pair)
            totals[str(6+4*j), *bins] += 1
        records.append(np.column_stack((ratio, target, errors)))
    require(sum(totals.values()) == len(codes))
    return totals, records


def visit(dbs, radio, view, passage, counts, samples):
    origin, blocks, vectors, bearings = dbs
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    b = unpack(raw, '<f8', 96, 12, 2)
    _, kept, packets_by_arm = packets(radio, passage, 'shared')
    clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
    lateral = {}
    for arm, (axis, m) in ARMS.items():
        key = view, axis, m
        masks, _, _ = cases(origin, blocks, vectors, view, axis, m)
        bits, raw = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(bits, 'u1', 96, 3)))
        z = unpack(raw, '<f8', 96, 12)
        if not m:
            base, original = masks, z
            keep = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
            require(not (keep & ~kept).any())
            verify_slots(unpack(slots, '<i2', 96, 12), keep)
        require(np.array_equal(masks, base) and np.array_equal(keep, np.isfinite(z)))
        delta, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        codes = windows(masks, unpack(delta, '<f8', 96, 3, 2))
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        target = unpack(data, '<f8', 96, 4, 7)[:, :3, 4:6]
        freq, records = evaluate(codes, b, z, keep, original, target)
        if axis == 'right':
            lateral[arm] = ([cutoff(s) for s in codes], records)
        diff = packets_by_arm[CASES.index((axis, m)), ..., :2]-packets_by_arm[CASES.index(('control', 0)), ..., :2]
        np.testing.assert_allclose(diff, np.broadcast_to(diff[:, :1], diff.shape), atol=1e-8, rtol=0.)
        valid = keep.reshape(96, 3, 4).sum(axis=2) >= 2
        np.testing.assert_allclose(target[valid], diff[:, ::4][valid], atol=1e-8, rtol=0.)
        np.testing.assert_allclose(np.linalg.norm(target[valid], axis=1), abs(m), atol=1e-8, rtol=0.)
        np.testing.assert_allclose((z-original)[keep], (b[..., 1]*diff[..., 0]-b[..., 0]*diff[..., 1])[keep],
                                   atol=1e-8, rtol=0.)
        counts.update({(arm, *key): n for key, n in freq.items()})
        samples[arm].extend(records)
    # Check within each replay rather than inferring coincidence from matching totals.
    right, left = lateral['right'], lateral['left']
    require(right[0] == left[0])
    for r, lft in zip(right[1], left[1], strict=True):
        np.testing.assert_allclose(r, lft*[1., -1., 1., 1.], rtol=0., atol=1e-6)


def statistics(samples):
    for arm in ARMS:
        data = np.concatenate(samples[arm])
        for j, method in enumerate(ESTIMATORS, 2):
            valid = np.isfinite(data[:, j])
            error = data[valid, j]
            target = np.abs(data[valid, 1])
            stats = (np.min(data[:, 0]), np.median(target), np.median(error),
                     np.median(np.abs(error)), np.quantile(np.abs(error), .90, method='linear'))
            yield dict(zip(STATS, (arm, method, len(error), *(f'{x:.9f}' for x in stats)), strict=True))


def reconstruct(root):
    populations, samples = defaultdict(Counter), defaultdict(list)
    with (checked_archives(root) as (dbs, views, stop),
          archive(root/'pixel-clock-v1.sqlite') as radio):
        require(digest(root/'pixel-clock-v1.sqlite') == meta(dbs[3])['hashes']['clock'])
        for view, passage, *_ in views:
            stop()
            visit(dbs, radio, view, passage, populations[passage], samples)
    positions = {(int(r['scheduled']), int(r['control_warn'])): i
                 for i, r in enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(populations) == 9)
    rows = []
    for c in populations.values():
        scheduled = sum(n for k, n in c.items() if k[0] == 'control')
        warned = sum(n for k, n in c.items() if k[0] == 'control' and k[1].isdigit())
        pos = positions[scheduled, warned]
        rows.extend(dict(zip(KEYS, (pos, *k), strict=True), encounters=n) for k, n in c.items())
    return sorted(rows, key=lambda row: tuple(row[k] for k in KEYS)), list(statistics(samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh folder for two aggregate tables')
    args = parser.parse_args()
    outputs = reconstruct(args.archives)
    report(*outputs)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, SUMMARY), outputs, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            for check, actual in zip(read(name), rows, strict=True):
                require(check.keys() == actual.keys())
                for key, v in actual.items():
                    if key in STATS[3:]:
                        require(abs(float(check[key])-float(v)) <= 1e-8)
                    else:
                        require(check[key] == str(v))


if __name__ == '__main__':
    main()
