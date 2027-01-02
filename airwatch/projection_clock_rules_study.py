"""Match the three primary timing rules by recording, history, window and report indices."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import file_digest
import json
from math import hypot
from pathlib import Path
import sqlite3

import numpy as np

from .projection_clock_rules import RULES, SCENARIOS, calculate, read, require
from .projection_frame_support_study import unpack


def compare(db, key):
    masks, deltas = [], []
    for clock in RULES:
        slots, reasons = db.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?',
                                    (key, clock)).fetchone()
        valid = unpack(slots, '<i2', 288, 4) >= 0
        require(np.array_equal(valid, unpack(reasons, 'u1', 288, 4) == 0))
        scores = []
        first = None
        for axis, shift in SCENARIOS:
            d, m, out = db.execute('SELECT delta,pairs,outside FROM trials WHERE id=? AND clock=? '
                                   'AND axis=? AND shift=?', (key, clock, axis, shift)).fetchone()
            used = valid & (unpack(out, 'u1', 288, 4) == 0)
            mask = unpack(m, 'u1', 288)
            require(np.array_equal(mask, used @ np.array([1, 2, 4, 8])))
            if first is None:
                first = mask
            require(np.array_equal(first, mask))
            delta = unpack(d, '<f8', 288, 2)
            enough = used.sum(1) >= 2
            require(np.isfinite(delta[enough]).all() and np.isnan(delta[~enough]).all())
            scores.append(delta)
        masks.append(first)
        deltas.append(scores)
    mask, delta = np.stack(masks), np.array(deltas)
    usable = np.array([k.bit_count() >= 2 for k in range(16)])[mask]
    same = usable.all(0) & (mask == mask[:1]).all(0)
    warn = np.linalg.norm(delta, axis=-1) >= 5
    code = np.array([1, 2, 4])
    values = np.column_stack((code @ usable, same, np.einsum('i,ijk->kj', code, warn)))
    freq = Counter(tuple(map(int, row)) for row in values)
    quiet = same & ~warn[:, 0].any(0)
    checks = np.column_stack((np.full(3, quiet.sum()), (warn[:, 1:] & quiet).sum(2)))
    # Independent enumeration by the contributing local receipt indices.
    audit = Counter()
    for w in range(288):
        membership = [tuple(k for k in range(4) if m[w] & (1 << k)) for m in masks]
        active = sum(1 << j for j, v in enumerate(membership) if len(v) >= 2)
        common = active == 7 and len(set(membership)) == 1
        flags = [sum(1 << j for j, block in enumerate(deltas) if hypot(*block[a][w]) >= 5)
                 for a in range(3)]
        audit[active, int(common), *flags] += 1
    require(freq == audit)
    return freq, checks


def study(db, stop):
    meta = {k: json.loads(v) for k, v in db.execute('SELECT key,value FROM meta')}
    require(meta['study'] == 'report_projection_v1' and meta['settings']['cut'] == 5)
    for rule, source in zip(RULES, ('shared', 'known', 'raw'), strict=True):
        require(meta['settings']['clocks'][rule] == ['same', source])
    for stem in ('report_projection', 'report_projection_study', 'pixel_clock'):
        with Path(__file__).with_name(stem+'.py').open('rb') as f:
            require(file_digest(f, 'sha256').hexdigest() == meta['hashes'][stem])
    counts = Counter()
    groups = defaultdict(lambda: np.zeros((3, 3), dtype=int))
    seen = set()
    for key, passage, signature in db.execute(
            "SELECT id,passage,signature FROM views WHERE profile='guarded' ORDER BY id"):
        stop()
        require(signature not in seen)
        seen.add(signature)
        joint, directions = compare(db, key)
        counts.update(joint)
        groups[passage] += directions
    require(len(seen) == 55 and len(groups) == 9)
    rows = [dict(usable=u, same=s, control=c, forward=f, right=r, windows=n)
            for (u, s, c, f, r), n in sorted(counts.items())]
    hist = []
    for j, clock in enumerate(RULES):
        table = Counter(tuple(map(int, g[j])) for g in groups.values())
        for (q, f, r), n in sorted(table.items()):
            hist.append(dict(clock=clock, quiet=q, forward=f, right=r, multiplicity=n))
    calculate(rows, hist, read('report_projection'))
    return rows, hist


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    args = parser.parse_args()
    def stop():
        if any((d/'STOP').exists() for d in [args.archive.parent, *args.stop_dir]):
            raise InterruptedError('stop requested')
    stop()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error('specify a fresh output directory under an existing directory')
    db = sqlite3.connect(args.archive.resolve().as_uri()+'?mode=ro', uri=True)
    try:
        tables = study(db, stop)
    finally:
        db.close()
    stop()
    args.output.mkdir()
    for name, rows in zip(('projection_clock_rules', 'projection_clock_direction'), tables, strict=True):
        with (args.output/(name+'.csv')).open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
