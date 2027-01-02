"""Join three existing camera archives read-only. Save only aggregate sign counts."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
import csv
from hashlib import file_digest
from itertools import product
import json
from math import hypot
from pathlib import Path
import sqlite3

import numpy as np

from .projection_frame_support_study import unpack
from .projection_vector_sign import AXES, BITS, FILES, KEYS, PAIRED, calculate, paired, read, require


def cases(origin, blocks, vectors, view, axis, shift):
    key = view, 'shared', axis, shift
    clause = ' WHERE id=? AND clock=? AND axis=? AND shift=?'
    raw, errors = origin.execute('SELECT pairs,delta FROM trials'+clause, key).fetchone()
    mask, code = blocks.execute('SELECT mask,code FROM blocks'+clause, key).fetchone()
    reports, fits = vectors.execute('SELECT mask,data FROM estimates'+clause, key).fetchone()
    masks = unpack(raw, 'u1', 96, 3)
    for blob in (mask, reports):
        require(np.array_equal(masks, unpack(blob, 'u1', 96, 3)))
    scores = unpack(errors, '<f8', 96, 3, 2)
    labels = unpack(code, 'u1', 96, 3)
    estimates = unpack(fits, '<f8', 96, 4, 7)[:, -1]
    require(masks.max() <= 15 and labels.max() <= 2)
    use = np.array([v.bit_count() >= 2 for v in range(16)])[masks]
    require(np.array_equal(use, labels > 0))
    require(np.isfinite(scores[use]).all() and np.isnan(scores[~use]).all())
    # Derive the window calls again from raw image residuals, not the archived codes.
    warnings = np.array([[hypot(x, y) >= 5 for x, y in row] for row in scores])
    require(np.array_equal(labels == 2, warnings))
    complete = use.all(1)
    require(np.isfinite(estimates[complete]).all() and np.isnan(estimates[~complete]).all())
    valid = estimates[complete]
    require((valid[:, 2] >= valid[:, 3]).all() and (valid[:, 3] > 0).all())
    require((valid[:, 6] >= 0).all() and (valid[:, 6] < 1e-6).all())
    return masks, valid, (labels[complete] == 2).any(1)


def signs(base, positive, negative):
    """Compare fitted directions directly, then by the unshifted error projection."""
    offset = positive[:, 4:6]
    require(np.allclose(np.linalg.norm(offset, axis=1), 25, atol=1e-8, rtol=0))
    require(np.array_equal(base[:, 4:6], np.zeros_like(offset)))
    require(np.allclose(negative[:, 4:6], -offset, atol=1e-8, rtol=0))
    decisions = []
    for data in (positive, negative):
        require(np.array_equal(data[:, 2:4], base[:, 2:4]))
        require(np.allclose(data[:, :2]-base[:, :2], data[:, 4:6], atol=1e-6, rtol=0))
        decisions.append(np.sum(data[:, :2]*data[:, 4:6], axis=1) > 0.)
    plus, minus = decisions
    for i, (e, n, *_) in enumerate(base):
        u, v = offset[i]
        error = (e*u+n*v)/hypot(u, v)
        require(plus[i] == (error > -25) and minus[i] == (error < 25))
        require((plus[i] and minus[i]) == (abs(error) < 25))
    return plus, minus


def study(origin, blocks, vectors, source_hash, stop):
    def metadata(db):
        return {k: json.loads(v) for k, v in db.execute('SELECT key,value FROM meta')}
    original, encounters, estimates = map(metadata, (origin, blocks, vectors))
    require(original['study'] == 'report_projection_v1' and original['settings']['cut'] == 5)
    require(encounters['study'] == 'projection_encounter_v1' and encounters['settings']['cut'] == 5)
    require(estimates['study'] == 'projection_vector_v1')
    require(estimates['settings']['fields'] == ['east_m', 'north_m', 's_max', 's_min',
                                                'target_e_m', 'target_n_m', 'spread_m'])
    require(estimates['settings']['order'][-1] == 'complete')
    require(source_hash == estimates['hashes']['source'] == encounters['hashes']['source'])
    views = None
    for db, meta in zip((origin, blocks, vectors), (original, encounters, estimates), strict=True):
        require(meta['settings']['clocks']['shared'] == ['same', 'shared'])
        query = "SELECT id,passage,config,signature,seed FROM views WHERE profile='guarded' ORDER BY id"
        found = db.execute(query).fetchall()
        if views is None:
            views = found
        require(found == views)
    require(len(views) == len({row[3] for row in views}) == 55)
    counts = defaultdict(Counter)
    joint = Counter()
    tallies = defaultdict(Counter)
    total = Counter()
    for view, passage, *_ in views:
        stop()
        args = origin, blocks, vectors, view
        masks, base, warned = cases(*args, 'control', 0)
        valid = np.array([v.bit_count() >= 2 for v in range(16)])[masks].sum(1)
        total.update(map(int, valid))
        positive_outcomes = {}
        for axis in AXES:
            m1, positive, p = cases(*args, axis, 25)
            m2, negative, n = cases(*args, axis, -25)
            require(np.array_equal(m1, masks) and np.array_equal(m2, masks))
            plus, minus = signs(base, positive, negative)
            positive_outcomes[axis] = p, plus
            for record in zip(warned, p, n, plus, minus, strict=True):
                counts[axis][tuple(map(int, record))] += 1
            for shift, flags, correct in ((25, p, plus), (-25, n, minus)):
                new = ~warned & flags
                tallies[axis, shift, passage].update(quiet=int((~warned).sum()), new=int(new.sum()),
                                                     correct=int((new & correct).sum()))
        fw, fc = positive_outcomes['along']
        rw, rc = positive_outcomes['right']
        require(rw[~warned].all())
        joint.update((int(a), int(b), int(c)) for a, b, c in zip(fw[~warned], fc[~warned], rc[~warned],
                                                                   strict=True))
    require(total[0] == 1441 and total[1]+total[2] == 394 and total[3] == 3445)
    rows = [dict(axis=axis, **dict(zip(BITS, k, strict=True)), encounters=counts[axis][k])
            for axis in AXES for k in KEYS]
    groups = []
    for axis in AXES:
        for shift in (25, -25):
            hist = Counter((t['quiet'], t['new'], t['correct']) for (a, s, _), t in tallies.items()
                           if (a, s) == (axis, shift))
            for (q, n, c), m in sorted(hist.items()):
                groups.append(dict(axis=axis, shift_m=shift, quiet_controls=q, new_warnings=n,
                                   correct=c, multiplicity=m))
    fits = [r for r in read('projection_vector') if r['fit'] == 'encounters']
    data = calculate(rows, groups, read('projection_encounter'), fits)
    for key, stats in data.items():
        print(*key, stats)
    cross = [dict(forward_warn=a, forward_correct=b, right_correct=c, encounters=joint[a, b, c])
             for a, b, c in product((0, 1), repeat=3)]
    print('Common warnings', paired(cross, data))
    return rows, groups, cross


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('origin', 'blocks', 'vectors', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    args = parser.parse_args()
    sources = (args.origin, args.blocks, args.vectors)
    dirs = {x.parent for x in sources} | set(args.stop_dir)
    def stop():
        if any((folder/'STOP').exists() for folder in dirs):
            raise InterruptedError('stop requested')
    stop()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error('specify a fresh output directory under an existing directory')
    with args.origin.open('rb') as f:
        source_hash = file_digest(f, 'sha256').hexdigest()
    with ExitStack() as stack:
        dbs = [stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)))
               for path in sources]
        tables = study(*dbs, source_hash, stop)
    stop()
    args.output.mkdir()
    for name, rows in zip((*FILES, PAIRED), tables, strict=True):
        with (args.output/(name+'.csv')).open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
