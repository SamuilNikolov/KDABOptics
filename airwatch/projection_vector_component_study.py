"""Compare ordinary and generalized fits on exactly the same archived updates."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .projection_vector_component import (FIELDS, FITS, KEYS, MULTIPLIER, REGIONS, TABLE,
                                          WIDTHS, read, report, require)
from .projection_vector_covariance import covariance
from .projection_vector_first_study import checked_archives
from .projection_vector_followup import evaluate
from .projection_vector_followup_study import paths
from .projection_vector_reversal_study import inputs, paired
from .projection_vector_support import counts
from .projection_vector_support_study import assess


def gains(rays, keep):
    """Use only the bearings, mask and stipulated report covariance to form both gains."""
    require(keep.ndim == 2 and keep.dtype.kind == 'b' and rays.shape == (*keep.shape, 2))
    require((keep.sum(1) >= 2).all() and np.isfinite(rays[keep]).all())
    np.testing.assert_allclose(np.linalg.norm(rays[keep], axis=1), 1., atol=1e-10, rtol=0.)
    a = np.where(keep[..., None], rays[..., ::-1]*[1., -1.], 0.)
    require((np.linalg.matrix_rank(a) == 2).all())
    eye = np.broadcast_to(np.eye(keep.shape[1]), (*keep.shape, keep.shape[1]))
    k = covariance(a) + eye*(~keep)[..., None]
    # Pad the missing slots with zeros in the design. Whitening still accounts
    # for the original lag between any two retained rows.
    lower = np.linalg.cholesky(k)
    white = np.linalg.solve(lower, a)
    ordinary = np.linalg.pinv(a)
    generalized = np.linalg.solve(lower.swapaxes(1, 2),
                                  np.linalg.pinv(white).swapaxes(1, 2)).swapaxes(1, 2)
    result = []
    for g in (ordinary, generalized):
        np.testing.assert_allclose(g @ a, np.broadcast_to(np.eye(2), (len(g), 2, 2)),
                                   rtol=0., atol=1e-9)
        result.append((g, g @ k @ g.swapaxes(1, 2)))
    delta = ordinary-generalized
    np.testing.assert_allclose(result[0][1]-result[1][1], delta @ k @ delta.swapaxes(1, 2),
                               rtol=1e-7, atol=1e-8)
    return result


def estimate(g, z, keep):
    require(z.shape == keep.shape and np.array_equal(keep, np.isfinite(z)))
    return (g @ np.where(keep, z, 0.)[..., None])[..., 0]


def visit(data, group, widths):
    b, distances, keep, (control, _, _), targets = data
    history = paths(*data)
    updates = [evaluate(c, h, 8) for c, h in zip(control, history, strict=True)]
    at = np.array([i for i, u in enumerate(updates) if u.state == 'updated'], dtype=int)
    if not len(at):
        return
    present = keep[at]
    require((present[:, :4].sum(1) >= 2).all() and present[:, -4:].any(1).all())
    solutions = {}
    for method, (g, cov) in zip(FITS, gains(b[at], present), strict=True):
        centers = [estimate(g, z[at], present) for z in distances]
        solutions[method] = centers, cov
    h = targets[at, 0]
    outcomes = {}
    for method, (centers, cov) in solutions.items():
        signs = paired(centers, h/25, h)
        if method == 'ordinary':
            require(np.array_equal(signs, [updates[i].sign for i in at]))
        for region in REGIONS:
            key = method, region
            results = list(assess(centers, cov, h, signs, MULTIPLIER[region]**2))
            outcomes[key] = [counts(r) for r, _ in results]
            widths[key].extend(w for _, w in results)
    for region in REGIONS:
        for i, a, b in zip(at, *(outcomes[m, region] for m in FITS), strict=True):
            for method, c in zip(FITS, (a, b), strict=True):
                key = int(updates[i].control), method, region
                group[key].update(c)
                group[key].update(same_point=a['point']*b['point'], same_both=a['both']*b['both'])


def reconstruct(root):
    by_passage = defaultdict(lambda: defaultdict(Counter))
    support = defaultdict(Counter)
    widths = defaultdict(list)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            data = inputs(*dbs, view)
            control = data[3][0]
            support[passage].update(n=len(control), warned=sum('W' in s for s in control))
            visit(data, by_passage[passage], widths)
    positions = {(int(r['scheduled']), int(r['control_warn'])): i for i, r in
                 enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(by_passage) == 9)
    rows = []
    for passage, group in by_passage.items():
        s = support[passage]
        i = positions[s['n'], s['warned']]
        rows.extend(dict(zip(KEYS, (i, *key), strict=True), **{f: c[f] for f in FIELDS})
                    for key, c in group.items())
    summaries = [dict(fit=m, region=r, n=len(values), minimum_m=f'{min(values):.3f}',
                      median_m=f'{np.median(values):.3f}')
                 for (m, r), values in widths.items()]
    return sorted(rows, key=lambda r: tuple(r[f] for f in KEYS)), summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='new directory for aggregate frequencies')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    report(*data)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, WIDTHS), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            require(read(name) == [{k: str(v) for k, v in r.items()} for r in rows])


if __name__ == '__main__':
    main()
