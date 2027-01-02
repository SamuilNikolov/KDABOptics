"""Propagate the original report covariance through each observed lateral update."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

import numpy as np

from .projection_vector_ellipse_study import LIMIT, THREE, fit_prefix
from .projection_vector_first_study import checked_archives
from .projection_vector_followup_study import paths
from .projection_vector_reversal_study import inputs
from .projection_vector_support import (FIELDS, KEYS, RULES, TABLE, WIDTHS, classify, counts,
                                        read, report, require)


def assess(fits, var, h, expected, limit):
    """Check direct interval endpoints against the unshifted component identity."""
    require(len(fits) == 3 and all(m.shape == h.shape == (len(expected), 2) for m in fits))
    require(var.shape == (len(expected), 2, 2) and np.isfinite(limit) and limit > 0)
    require(np.isfinite(var).all() and np.isfinite(h).all() and np.isfinite(fits).all())
    np.testing.assert_allclose(np.linalg.norm(h, axis=1), 25, atol=1e-8, rtol=0.)
    axis = h/25
    e, right, left = ((axis*v).sum(1) for v in fits)
    np.testing.assert_allclose(right, e+25, atol=1e-6, rtol=0.)
    np.testing.assert_allclose(left, e-25, atol=1e-6, rtol=0.)
    variance = np.einsum('bi,bij,bj->b', axis, var, axis)
    require((variance > 0).all())
    radii = np.sqrt(limit*variance)
    for i, (err, w) in enumerate(zip(e, radii, strict=True)):
        result = classify(err, w)
        require(result.point == expected[i])
        for projected, label in ((right[i], result.right), (-left[i], result.left)):
            lo, hi = projected-w, projected+w
            require(('P' if lo > 0 else 'N' if hi < 0 else 'Z') == label)
            require((lo > 25 or hi < 25) == result.missed)
        require((result.right == result.left == 'P') == (abs(err)+w < 25))
        yield result, float(w)


def visit(data, group, widths):
    b, distances, keep, (control, right, _), targets = data
    history = paths(*data)
    start = np.array([s.find('W') for s in right])
    for j in range(3):
        k = 4*(j+1)
        fresh = keep[:, k-4:k].any(1)
        at = np.flatnonzero(fresh & (start >= 0) & (start <= j))
        if not len(at):
            continue
        selected = keep[at, :k]
        values = [fit_prefix(b[at, :k], z[at, :k], selected) for z in distances]
        means = [v[0] for v in values]
        var = values[0][1]
        for other in values[1:]:
            np.testing.assert_array_equal(var, other[1])
        valid = np.array([history[i][j] != 'U' for i in at])
        require(np.array_equal(np.isfinite(var).all((1, 2)), valid))
        if not valid.any():
            continue
        at = at[valid]
        est = [m[valid] for m in means]
        h = targets[at, start[at]]
        signs = [history[i][j] for i in at]
        for rule, limit in zip(RULES, (LIMIT, THREE), strict=True):
            for i, (outcome, w) in zip(at, assess(est, var[valid], h, signs, limit), strict=True):
                key = 4*int(j-start[i]), int('W' in control[i][:j+1]), rule
                group[key].update(counts(outcome))
                widths[key[0], rule].append(w)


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
    summaries = [dict(delay=d, rule=rule, n=len(values), minimum_m=f'{min(values):.3f}',
                      median_m=f'{np.median(values):.3f}')
                 for (d, rule), values in sorted(widths.items())]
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
