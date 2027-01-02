"""Replay both lateral shifts on the original reports without changing the observation times."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .distinct_study import read as archive
from .field_scale import digest
from .projection_frame_support_study import unpack
from .projection_vector_axes import ARMS, KEYS, TABLE, read, report, require
from .projection_vector_covariance import LIMIT
from .projection_vector_ellipse import cutoff
from .projection_vector_ellipse_study import fit_prefix, squared
from .projection_vector_first_study import checked_archives, verify_slots
from .projection_vector_schedule_study import windows
from .projection_vector_sign_study import cases
from .report_projection import CASES
from .report_projection_study import packets
from .trial_archive import meta


def dot(x, y):
    return np.einsum('ij,ij->i', x, y)


def components(fit, bearing, axis):
    """Split the known-axis score without refitting. All three inputs use east, north."""
    require(fit.shape == bearing.shape == axis.shape == (len(fit), 2))
    for unit in (bearing, axis):
        np.testing.assert_allclose(dot(unit, unit), 1., atol=1e-10, rtol=0.)
    normal = bearing[:, ::-1]*[-1., 1.]
    across = dot(fit, normal)*dot(axis, normal)
    along = dot(fit, bearing)*dot(axis, bearing)
    value = dot(fit, axis)
    np.testing.assert_allclose(across+along, value, atol=1e-7, rtol=1e-10)
    return across, along, value


def sign(x, radius=0.):
    require(np.isfinite(x).all() and np.isfinite(radius).all() and np.all(radius >= 0))
    return np.where(x > radius, 'P', np.where(x < -radius, 'N', 'Z'))


def interval(fit, cov, direction):
    radius = np.sqrt(LIMIT*np.einsum('ij,ijk,ik->i', direction, cov, direction))
    return sign(dot(fit, direction), radius)


def evaluate(codes, b, z, keep, reports, shifts, side):
    """No fit uses observations after the first warning. Shifts enter only for scoring."""
    n = len(codes)
    require(b.shape == reports.shape == (n, 12, 2) and shifts.shape == (n, 3, 2))
    require(z.shape == keep.shape == (n, 12) and np.array_equal(keep, np.isfinite(z)))
    require(side in (-1, 0, 1))
    first = np.array([s.find('W') for s in codes])
    result = [(cutoff(s), *(['-']*7)) for s in codes]
    for j in range(3):
        at = np.flatnonzero(first == j)
        if not len(at):
            continue
        k = 4*(j+1)
        use, rays, distances = keep[at, :k], b[at, :k], z[at, :k]
        require((use[:, -4:].sum(axis=1) >= 2).all())
        center, var, _ = fit_prefix(rays, distances, use)
        total = np.where(use[..., None], rays, 0.).sum(axis=1)
        length = np.linalg.norm(total, axis=1)
        ends = k-1-use[:, ::-1].argmax(axis=1)
        motion = reports[at, ends]-reports[at, use.argmax(axis=1)]
        radial = dot(motion, total)
        require((radial <= 0.).all())
        good = np.isfinite(center).all(axis=1) & (length > 0) & (radial < 0.)
        for i in at[~good]:
            result[i] = (cutoff(codes[i]), *(['U']*7))
        if not good.any():
            continue
        x, cov = center[good], var[good]
        bearing = total[good]/length[good, None]
        normal = bearing[:, ::-1]*[-1., 1.]*(side or 1)
        ni = interval(x, cov, normal)
        origin = np.where(squared(x, cov) > LIMIT, 'out', 'in')
        if side:
            target = shifts[at[good], j]
            np.testing.assert_allclose(np.linalg.norm(target, axis=1), 25., atol=1e-8, rtol=0.)
            u = target/np.linalg.norm(target, axis=1)[:, None]
            alignment = dot(normal, u)
            require((alignment >= 0.).all())
            across, _, course = components(x, bearing, u)
            oriented = alignment > 0.
            np.testing.assert_array_equal(sign(across[oriented]), sign(dot(normal, x)[oriented]))
            dist = distances[good]
            short = -side*np.nanmean(dist[:, -4:], axis=1)
            long = -side*np.nanmean(dist, axis=1)
            values = (sign(short), sign(long), sign(across), sign(course), ni, interval(x, cov, u), origin)
        else:
            dash = ['-']*len(x)
            values = (dash, dash, dash, dash, ni, dash, origin)
        for i, *row in zip(at[good], *values, strict=True):
            result[i] = (cutoff(codes[i]), *map(str, row))
        if side:
            for i in at[good][~oriented]:
                result[i] = (cutoff(codes[i]), *(['U']*7))
    return result


def visit(dbs, radio, view, passage, checks):
    origin, blocks, vectors, bearings = dbs
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    b = unpack(raw, '<f8', 96, 12, 2)
    _, kept, packets_by_arm = packets(radio, passage, 'shared')
    clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
    result = Counter()
    for arm, (axis, m) in ARMS.items():
        key = view, axis, m
        masks, _, _ = cases(origin, blocks, vectors, view, axis, m)
        reports = packets_by_arm[CASES.index((axis, m)), ..., :2]
        bits, raw, motion, signed = bearings.execute(
            'SELECT mask,z_m,radial_m,signed_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(bits, 'u1', 96, 3)))
        z = unpack(raw, '<f8', 96, 12)
        if not m:
            base, original = masks, z
            keep = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
            require(not (keep & ~kept).any())
            verify_slots(unpack(slots, '<i2', 96, 12), keep)
        require(np.array_equal(masks, base))
        count = keep.reshape(96, 3, 4).sum(axis=2)
        valid = count >= 2
        dist = unpack(signed, '<f8', 96, 3)
        require(np.array_equal(np.isfinite(dist), valid))
        require((unpack(motion, '<f8', 96, 3)[valid] < 0.).all())
        np.testing.assert_allclose((dist*count)[valid], -np.nansum(z.reshape(96, 3, 4), axis=2)[valid],
                                   atol=1e-8, rtol=0.)
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        target = unpack(data, '<f8', 96, 4, 7)[:, :3, 4:6]
        delta, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        codes = windows(masks, unpack(delta, '<f8', 96, 3, 2))
        outcomes = evaluate(codes, b, z, keep, reports, target, int(np.sign(m)))
        # Check the injected difference independently of the estimates.
        diff = reports-packets_by_arm[CASES.index(('control', 0)), ..., :2]
        np.testing.assert_allclose((z-original)[keep], (b[..., 1]*diff[..., 0]-b[..., 0]*diff[..., 1])[keep],
                                   atol=1e-8, rtol=0.)
        np.testing.assert_allclose(diff, np.broadcast_to(diff[:, :1], diff.shape), atol=1e-8, rtol=0.)
        np.testing.assert_allclose(target[valid], diff[:, ::4][valid], atol=1e-8, rtol=0.)
        checks[arm].update(usable=int(valid.sum()), wrong=int(((dist*m <= 0) & valid).sum()),
                           warned=sum(s.count('W') for s in codes))
        result.update((arm, *outcome) for outcome in outcomes)
    return result


def reconstruct(root):
    counts, checks = defaultdict(Counter), defaultdict(Counter)
    with (checked_archives(root) as (dbs, views, stop),
          archive(root/'pixel-clock-v1.sqlite') as radio):
        require(digest(root/'pixel-clock-v1.sqlite') == meta(dbs[3])['hashes']['clock'])
        for view, passage, *_ in views:
            stop()
            counts[passage].update(visit(dbs, radio, view, passage, checks))
    for arm, (axis, m) in ARMS.items():
        r, = (r for r in read('projection_encounter') if (r['profile'], r['clock'], r['axis'], r['shift_m'])
              == ('guarded', 'shared', axis, str(m)))
        require(checks[arm]['warned'] == int(r['blocks_warned']))
        require(checks[arm]['usable'] == int(r['blocks_usable']))
        if m:
            w, = (w for w in read('projection_display_overlap')
                  if (w['profile'], w['clock'], w['shift_m']) == ('guarded', 'shared', str(m)))
            require(checks[arm]['wrong'] == int(w['wrong']))
    groups = read('projection_vector_ellipse_groups')
    # Identify the public row by the control schedule alone, without scoring the shifts.
    positions = {(int(r['scheduled']), int(r['control_warn'])): i for i, r in enumerate(groups, 1)}
    require(len(positions) == len(groups) == len(counts) == 9)
    rows = []
    for c in counts.values():
        scheduled = sum(n for k, n in c.items() if k[0] == 'control')
        warned = sum(n for k, n in c.items() if k[0] == 'control' and k[1].isdigit())
        pos = positions[scheduled, warned]
        rows.extend(dict(zip(KEYS, (pos, *k), strict=True), encounters=n) for k, n in c.items())
    return sorted(rows, key=lambda row: tuple(row[k] for k in KEYS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='new file for aggregate frequencies')
    args = parser.parse_args()
    rows = reconstruct(args.archives)
    report(rows)
    if args.write:
        with args.write.open('x', encoding='utf8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=(*KEYS, 'encounters'), lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    else:
        require(read(TABLE) == [{k: str(v) for k, v in row.items()} for row in rows])


if __name__ == '__main__':
    main()
