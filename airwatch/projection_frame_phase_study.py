"""Score common request phases from the frozen retiming archive, one recording at a time."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import sqlite3

import numpy as np

from .projection_frame_phase import ARMS, FIELDS, cells, read, require, summary
from .projection_frame_support_study import observations, recordings


def compare(blobs, parts):
    """Classify baseline events over the offset neighborhood at each phase."""
    _, mask, delta, _, usable = observations(blobs)
    paired = usable & (mask == mask[:, :1])
    warn = np.linalg.norm(delta, axis=-1) >= 5
    control = np.broadcast_to(warn[:, :1], warn.shape).copy()
    control[:, 0] = False
    event = paired & ~control & warn
    counts = []
    for p in parts:
        indices = np.array(p.test_ticks) + 6
        baseline = event[p.nominal_tick+6]
        complete = paired[indices].all(axis=0)
        interrupted = control[indices].any(axis=0)
        lost = baseline & ~event[indices].all(axis=0)
        flags = (baseline, baseline & ~lost, lost & ~complete,
                 lost & complete & interrupted, lost & complete & ~interrupted)
        counts.append(np.stack([z.sum(-1) for z in flags], axis=-1))
    return np.stack(counts), event.sum(-1)


def independent(blobs, parts):
    """Check all cells with masks, squared distances and a worst-state code per window."""
    _, mask, delta, _, _ = observations(blobs)
    enough = np.array([i.bit_count() >= 2 for i in range(16)])[mask]
    above = np.sum(delta**2, axis=-1) >= 25
    # In order of increasing priority, persistent, quiet, warned control, unsupported.
    state = (~above).astype('u1')
    state[:, 1:] = np.where(above[:, :1], 2, state[:, 1:])
    state[~enough | (mask != mask[:, :1])] = 3
    for p in parts:
        lo, hi = p.test_ticks[0]+6, p.test_ticks[-1]+6
        outcome = state[lo:hi+1].max(axis=0)
        baseline = state[p.nominal_tick+6] == 0
        yield np.array([[int(b.sum()), *np.bincount(y[b], minlength=4)[[0, 3, 2, 1]]]
                        for b, y in zip(baseline, outcome, strict=True)])


def study(db, stop):
    parts = tuple(cells())
    counts = np.zeros((len(parts), len(ARMS), len(FIELDS)), dtype=np.int64)
    totals = np.zeros((13, len(ARMS)), dtype=np.int64)
    widths = np.array([p.width for p in parts])
    sizes = Counter()
    by_group = defaultdict(lambda: np.zeros(len(ARMS), dtype=np.int64))
    for group, blobs in recordings(db, stop):
        block, events = compare(blobs, parts)
        np.testing.assert_array_equal(block, np.stack(list(independent(blobs, parts))))
        counts += block
        totals += events
        sizes[group] += 288
        by_group[group] += widths @ (block[..., 0]-block[..., 1])
    require(len(sizes) == 9)
    rows, hist = [], []
    parent = read('projection_retiming')
    for j, (axis, shift) in enumerate(ARMS):
        ref, = [v for v in parent if (v['profile'], v['clock'], v['axis'], int(v['shift_m']))
                == ('guarded', 'shared', axis, shift)]
        require(all(int(ref[f'events_{i:+d}']) == n for i, n in zip(range(-6, 7), totals[:, j], strict=True)))
        for p, values in zip(parts, counts[:, j], strict=True):
            rows.append(dict(axis=axis, shift_m=shift, scheduled=sum(sizes.values()),
                             start=p.start, end=p.end, nominal_tick=p.nominal_tick,
                             first_tick=p.test_ticks[0], last_tick=p.test_ticks[-1],
                             **dict(zip(FIELDS, map(int, values), strict=True)),
                             lost=int(values[0]-values[1])))
        histogram = Counter((n, int(by_group[g][j])) for g, n in sizes.items())
        for (n, mass), k in sorted(histogram.items()):
            hist.append(dict(axis=axis, shift_m=shift, scheduled=n, loss_integral=mass, multiplicity=k))
    summary(rows, hist, parent, read('projection_frame_support'))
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
    for name, rows in zip(('projection_frame_phase', 'projection_frame_phase_groups'), tables, strict=True):
        with (args.output/(name+'.csv')).open('x', encoding='utf8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)


if __name__ == '__main__':
    main()
