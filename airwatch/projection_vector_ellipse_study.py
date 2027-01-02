"""First-warning ellipse checks. Read existing simulated archives one view at a time."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from . import projection_vector_schedule as prior
from .projection_frame_support_study import unpack
from .projection_vector import FIELDS
from .projection_vector_covariance import LIMIT, covariance, solve
from .projection_vector_ellipse import (ARMS, GROUP_KEYS, GROUPS, KEYS, TABLE, cutoff, group_values,
                                        read, report, require, tally)
from .projection_vector_first_study import checked_archives, prefix, score, verify_slots
from .projection_vector_schedule_study import windows
from .projection_vector_sign_study import cases


THREE = -2*np.log(.05/3)


def fit_prefix(b, z, keep):
    """Inputs stop at the current decision. Missing rows keep their scheduled times."""
    require(z.shape == keep.shape and b.shape == (*z.shape, 2) and keep.dtype.kind == 'b')
    require(np.array_equal(keep, np.isfinite(z)))
    require(z.ndim == 2 and z.shape[1] in (4, 8, 12))
    a = np.where(keep[..., None], b[..., ::-1]*[1., -1.], 0.)
    values = np.where(keep, z, 0.)
    center, correlated = solve(a, values, covariance(a))
    other, independent = solve(a, values, covariance(a, rho=0.))
    np.testing.assert_array_equal(center, other)
    reference = prefix(b, z, keep, z.shape[1]//4)
    np.testing.assert_allclose(center, reference, rtol=0, atol=1e-6)
    return reference, correlated, independent


def squared(error, var):
    y = np.linalg.solve(np.linalg.cholesky(var), error[..., None])
    return np.square(y).sum(axis=(1, 2))


def classify(center, var, truth, control, limit):
    """Classify fitted rows only. A closed interval touching zero has code Z."""
    require(center.shape == truth.shape and center.shape == (len(center), 2))
    require(var.shape == (len(center), 2, 2) and np.isfinite(limit) and limit > 0)
    require(all(np.isfinite(v).all() for v in (center, var, truth)))
    require(np.allclose(var, var.swapaxes(1, 2), rtol=1e-9, atol=1e-10))
    zero = squared(center, var) > limit
    missed = squared(center-truth, var) > limit
    if control:
        require(not truth.any())
        sign = ['X']*len(center)
    else:
        length = np.linalg.norm(truth, axis=1)
        require((length > 0).all())
        u = truth/length[:, None]
        mean = (u*center).sum(1)
        radius = np.sqrt(limit*np.einsum('bi,bij,bj->b', u, var, u))
        require(np.isfinite(radius).all() and (radius > 0).all())
        sign = np.where(mean > radius, 'P', np.where(mean < -radius, 'N', 'Z'))
    return [s+str(int(i))+str(int(j)) for s, i, j in zip(sign, zero, missed, strict=True)]


def decisions(codes, b, z, keep, base, targets, control):
    """Form each stream's estimate before accessing control or target information."""
    n = len(codes)
    require(keep.shape == z.shape == base.shape == (n, 12) and b.shape == (n, 12, 2))
    require(targets.shape == (n, 3, 2))
    require(np.array_equal(keep, np.isfinite(z)) and np.array_equal(keep, np.isfinite(base)))
    first = np.array([s.find('W') for s in codes])
    result = [(cutoff(s), '-', '-', '-', '-') for s in codes]
    for j in range(3):
        at = np.flatnonzero(first == j)
        if not len(at):
            continue
        k = 4*(j+1)
        present = keep[at, :k]
        require((present[:, -4:].sum(1) >= 2).all())
        rays = b[at, :k]
        center, corr, indep = fit_prefix(rays, z[at, :k], present)
        truth = targets[at, j]
        np.testing.assert_allclose(np.linalg.norm(truth, axis=1), 0 if control else 25, atol=1e-8, rtol=0)
        ref = prefix(rays, base[at, :k], present, j+1)
        np.testing.assert_allclose(center, ref+truth, rtol=0, atol=1e-6)
        good = np.isfinite(center[:, 0])
        for i in at[~good]:
            result[i] = (cutoff(codes[i]), 'U', '-', '-', '-')
        if not good.any():
            continue
        x, target, original = center[good], truth[good], ref[good]
        flags = ['-']*len(x) if control else score(x, target)
        for var in (corr[good], indep[good]):
            np.testing.assert_allclose(squared(x-target, var), squared(original, var), atol=1e-6, rtol=1e-7)
        checks = [classify(x, v[good], target, control, bound)
                  for v, bound in ((corr, LIMIT), (corr, THREE), (indep, LIMIT))]
        for i, flag, *statuses in zip(at[good], flags, *checks, strict=True):
            result[i] = (cutoff(codes[i]), str(flag), *statuses)
    return result


def visit(origin, blocks, vectors, bearings, view):
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    b = unpack(raw, '<f8', 96, 12, 2)
    counts, population = Counter(), Counter()
    codes, signs = [], []
    for arm, (axis, m) in zip(ARMS, prior.ARMS, strict=True):
        key = view, axis, m
        clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
        masks, _, _ = cases(origin, blocks, vectors, view, axis, m)
        mask, raw = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(mask, 'u1', 96, 3)))
        z = unpack(raw, '<f8', 96, 12)
        if not m:
            original, base = masks, z
            keep = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
            verify_slots(unpack(slots, '<i2', 96, 12), keep)
        require(np.array_equal(masks, original))
        delta, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        code = windows(masks, unpack(delta, '<f8', 96, 3, 2))
        codes.append(code)
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        targets = unpack(data, '<f8', 96, 4, 7)[:, :3, 4:6]
        outcomes = decisions(code, b, z, keep, base, targets, not m)
        counts.update((arm, *v) for v in outcomes)
        if m:
            signs.append([v[1] for v in outcomes])
    for key in zip(*codes, *signs, strict=True):
        population.update(dict(zip(prior.GROUP_KEYS, prior.group_values(*key), strict=True)))
    return counts, population


def rows(freq):
    return [dict(zip(KEYS, key, strict=True), encounters=n) for key, n in sorted(freq.items())]


def reconstruct(root):
    freq, populations = defaultdict(Counter), defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        settings, = dbs[2].execute("SELECT value FROM meta WHERE key='settings'").fetchone()
        info = json.loads(settings)
        require(info['fields'] == list(FIELDS) and info['order'] == ['first', 'second', 'third', 'complete'])
        for view, passage, *_ in views:
            stop()
            cell, base = visit(*dbs, view)
            freq[passage].update(cell)
            populations[passage].update(base)
    totals, groups = Counter(), []
    for passage, counts in freq.items():
        totals.update(counts)
        extra = group_values(tally(rows(counts))[0])
        original = [populations[passage][name] for name in prior.GROUP_KEYS]
        groups.append((*original, *extra))
    return rows(totals), [dict(zip(GROUP_KEYS, row, strict=True)) for row in sorted(groups)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh directory for aggregate counts')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    report(*data)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, result in zip((TABLE, GROUPS), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=result[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(result)
        else:
            require(read(name) == [{k: str(v) for k, v in row.items()} for row in result])


if __name__ == '__main__':
    main()
