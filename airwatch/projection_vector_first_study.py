"""Replay existing archives read-only, one view at a time. Export aggregate counts only."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, closing, contextmanager
import csv
from hashlib import file_digest
import json
from math import hypot
from pathlib import Path
import sqlite3

import numpy as np

from .projection_frame_support_study import unpack
from .projection_vector import fit
from .projection_vector_first import (GROUP_KEYS, GROUPS, KEYS, TABLE, group_counts, read,
                                      require, summarize)
from .projection_vector_sign_study import cases


def prefix(bearings, distances, present, window):
    """Fit only rows up to this decision. No other stream or scoring information."""
    if window not in (1, 2, 3):
        raise ValueError('invalid cutoff')
    k = 4*window
    return fit(bearings[:, :k], distances[:, :k], present[:, :k])[:, :2]


def score(estimates, shift):
    """A missing estimate remains distinct from an estimate on the wrong side."""
    require(not np.isinf(estimates).any() and np.isfinite(shift).all())
    require(np.array_equal(np.isnan(estimates[:, 0]), np.isnan(estimates[:, 1])))
    half = np.sum(estimates*shift, axis=1)
    return np.where(np.isnan(half), 'U', np.where(half > 0, 'C', 'I'))


def first(scores):
    """0 means no warning, otherwise the first completed block numbered from 1."""
    require(scores.ndim == 3 and scores.shape[1:] == (3, 2) and np.isfinite(scores).all())
    return np.array([next((i for i, xy in enumerate(row, 1) if hypot(*xy) >= 5), 0)
                     for row in scores], dtype=int)


def verify_slots(slots, present):
    require(slots.shape == present.shape and slots.shape[1] == 12)
    require(np.all(~present | ((slots >= 60) & (slots <= 30*np.arange(3, 15)))))


def visit(origin, blocks, vectors, bearings, view):
    # Reconcile window support and calls with the three existing archives.
    masks, base, warned = cases(origin, blocks, vectors, view, 'control', 0)
    full = np.array([m.bit_count() >= 2 for m in range(16)])[masks]
    present = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
    complete = full.all(1)
    slots, data = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                   (view,)).fetchone()
    verify_slots(unpack(slots, '<i2', 96, 12), present)
    b = unpack(data, '<f8', 96, 12, 2)[complete]
    keep = present[complete]
    results = []
    control = None
    for axis, m in (('control', 0), ('along', 25), ('right', 25)):
        if m:
            other, archive, calls = cases(origin, blocks, vectors, view, axis, m)
            require(np.array_equal(other, masks))
        else:
            archive, calls = base, warned
        key = (view, axis, m)
        clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
        raw, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        triggered = first(unpack(raw, '<f8', 96, 3, 2)[complete])
        require(np.array_equal(triggered > 0, calls))
        if axis == 'right':
            require(np.all(triggered == 1))
        bits, distances = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(bits, 'u1', 96, 3)))
        z = unpack(distances, '<f8', 96, 12)[complete]
        require(np.array_equal(np.isfinite(z), keep))
        if not len(z):
            continue
        estimates = [prefix(b, z, keep, j) for j in (1, 2, 3)]
        np.testing.assert_allclose(estimates[-1], archive[:, :2], atol=1e-6, rtol=0)
        if not m:
            control = estimates
            continue
        # The constant target displacement enters only for scoring and verification.
        truth = archive[:, 4:6]
        np.testing.assert_allclose(np.linalg.norm(truth, axis=1), 25, rtol=0, atol=1e-8)
        labels = []
        for estimate, zero in zip(estimates, control, strict=True):
            labels.append(score(estimate, truth))
            np.testing.assert_allclose(estimate, zero+truth, rtol=0, atol=1e-6, equal_nan=True)
            require(np.array_equal(labels[-1], score(zero+truth, truth)))
        results.append((triggered, [''.join(row) for row in zip(*labels, strict=True)]))
    states = Counter({k: int((full.sum(1) == k).sum()) for k in range(4)})
    states['control'] = int(warned.sum())
    counts = Counter()
    if complete.any():
        (i, f), (j, r) = results
        counts.update((int(i[k]), int(j[k]), f[k], r[k]) for k in np.flatnonzero(~warned))
    return counts, states


@contextmanager
def checked_archives(root):
    def stop():
        if any((p/'STOP').exists() for p in (root, root.parent, root/'panel536', root/'clock12')):
            raise InterruptedError('stop requested')
    stop()
    names = ('report-projection', 'projection-encounter', 'projection-vector', 'projection-bearing')
    paths = [root/(name+'-v1.sqlite') for name in names]
    with ExitStack() as stack:
        dbs = [stack.enter_context(closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro', uri=True)))
               for p in paths]
        meta = [{k: json.loads(v) for k, v in db.execute('SELECT key,value FROM meta')} for db in dbs]
        for name, info in zip(names, meta, strict=True):
            require(info['study'] == name.replace('-', '_')+'_v1')
            require(info['settings']['clocks']['shared'] == ['same', 'shared'])
        require(meta[0]['settings']['cut'] == meta[1]['settings']['cut'] == 5)
        with paths[0].open('rb') as stream:
            digest = file_digest(stream, 'sha256').hexdigest()
        require(all(m['hashes']['source'] == digest for m in meta[1:]))
        with paths[-1].open('rb') as stream:
            require(meta[2]['hashes']['bearings'] == file_digest(stream, 'sha256').hexdigest())
        query = "SELECT id,passage,config,signature FROM views WHERE profile='guarded' ORDER BY id"
        views = dbs[0].execute(query).fetchall()
        require(len(views) == len({row[3] for row in views}) == 55)
        require(all(db.execute(query).fetchall() == views for db in dbs[1:]))
        yield dbs, views, stop
        stop()


def reconstruct(root):
    totals, counts, groups = Counter(), Counter(), defaultdict(Counter)
    with checked_archives(root) as (dbs, views, stop):
        for view, passage, *_ in views:
            stop()
            freq, state = visit(*dbs, view)
            totals.update(state)
            counts.update(freq)
            group = groups[passage]
            for (window, _, f, r), n in freq.items():
                for k, value in group_counts(window, f, r).items():
                    group[k] += n*value
    require((totals[0], totals[1]+totals[2], totals[3], totals['control']) == (1441, 394, 3445, 474))
    table = [dict(zip(KEYS, key, strict=True), encounters=n) for key, n in sorted(counts.items())]
    hist = sorted(tuple(row[k] for k in GROUP_KEYS) for row in groups.values())
    return table, [dict(zip(GROUP_KEYS, row, strict=True)) for row in hist]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh directory for aggregate counts')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    cells, joint, contrasts = summarize(*data)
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
    for key, counts in {**cells, **joint}.items():
        print(key, dict(counts))
    print({k: tuple(round(float(x), 2) for x in v) for k, v in contrasts.items()})


if __name__ == '__main__':
    main()
