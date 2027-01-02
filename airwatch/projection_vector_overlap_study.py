"""Replay a change of image point at each original first warning, one view at a time."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from . import projection_vector_ellipse as prior
from . import projection_vector_ellipse_study as ellipses
from .distinct_study import read as archive
from .field_scale import digest
from .projection_bearing import horizontal
from .projection_frame_support_study import unpack
from .projection_vector_first_study import checked_archives, verify_slots
from .projection_vector_overlap import (ARMS, GROUPS, KEYS, SETS, TABLE, USES, flags, label, read,
                                        report, require, validation)
from .projection_vector_schedule import ARMS as OFFSETS
from .projection_vector_schedule_study import windows
from .report_projection import CASES, evaluate
from .report_projection_study import packets
from .trial_archive import meta


def compare(original, replacement, rays, relative, keep, targets, control):
    """Both fits stop at the *original* first warning. Only then consult replacement warnings."""
    require(len(original) == len(replacement) == len(keep))
    outcomes, distances = [], []
    for b in rays:
        base, shifted = [np.where(keep, b[..., 1]*x[..., 0]-b[..., 0]*x[..., 1], np.nan)
                         for x in relative]
        distances.append(shifted)
        outcomes.append(ellipses.decisions(original, b, shifted, keep, base, targets, control))
    result = []
    for code, other, old, new in zip(original, replacement, *outcomes, strict=True):
        require(len(code) == len(other) == 3 and old[0] == new[0])
        require(all(a == b or (a in 'QW' and b in 'QW') for a, b in zip(code, other, strict=True)))
        j = code.find('W')
        if j < 0:
            result.append((old[0], '-', '-', '-'))
        else:
            require(old[1] != 'U')
            result.append((old[0], label(old[2]), label(new[2]), other[j]))
    return result, distances[0], outcomes[0]


def verify(dbs, views, anchors, radio, root):
    origin, _, vectors, bearings = dbs
    a, b, v = map(meta, (anchors, bearings, vectors))
    require(a['study'] == 'projection_anchors_v1' and meta(radio)['study'] == 'pixel_clock_v1')
    require(a['parent'] == b['parent'] == meta(origin))
    require(a['hashes']['source'] == b['hashes']['source'])
    require(a['hashes']['clock'] == b['hashes']['clock'] == v['hashes']['clock']
            == digest(root/'pixel-clock-v1.sqlite'))
    require(a['parent']['parent']['grid']['parent']['hashes']['optics']
            == digest(Path(__file__).resolve().parents[1]/'optics.py'))
    query = "SELECT id,passage,config,signature FROM views WHERE profile='guarded' ORDER BY id"
    require(anchors.execute(query).fetchall() == views)


def visit(dbs, anchors, radio, view, passage):
    origin, _, vectors, bearings = dbs
    camera, = origin.execute('SELECT camera FROM views WHERE id=?', (view,)).fetchone()
    lens = lens_from_record(json.loads(camera), 0, True)
    where = " WHERE id=? AND clock='shared'"
    frames, reasons, observed, exact = anchors.execute(
        'SELECT slots,reason,measured,reference FROM exposures'+where, (view,)).fetchone()
    slots, reason, raw = bearings.execute('SELECT slots,reason,bearings FROM exposures'+where, (view,)).fetchone()
    shape = 96, 12
    slots = unpack(slots, '<i2', *shape)
    reason = unpack(reason, 'u1', *shape)
    require(np.array_equal(slots, unpack(frames, '<i2', *shape)) and np.array_equal(slots >= 0, reason == 0))
    require(np.array_equal(reason, unpack(reasons, 'u1', *shape)))
    points = [unpack(x, '<f8', *shape, 2) for x in (observed, exact)]
    rays = [horizontal(lens, xy) for xy in points]
    np.testing.assert_allclose(rays[0], unpack(raw, '<f8', *shape, 2), rtol=0, atol=1e-12)
    _, kept, all_reports = packets(radio, passage, 'shared')
    require(np.array_equal(kept, reason != 1))
    reports = all_reports[[CASES.index(arm) for arm in OFFSETS]]
    relative = reports[..., :2]-lens.eye[:2]
    observed, exact = [evaluate(lens, reports, point, reason)[:2] for point in points]
    require(np.array_equal(observed[1], exact[1]))
    masks = observed[1][0]
    present = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(shape)
    verify_slots(slots, present)
    outcomes, check = [], Counter()
    for i, (name, offset) in enumerate(zip(ARMS, OFFSETS, strict=True)):
        key = view, *offset
        clause = where+' AND axis=? AND shift=?'
        mask, old, new = anchors.execute('SELECT mask,measured,reference FROM decisions'+clause, key).fetchone()
        bits, distances = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(observed[1][i], masks))
        require(all(np.array_equal(unpack(x, 'u1', 96, 3), masks) for x in (mask, bits)))
        codes = []
        for blob, delta in ((old, observed[0][i]), (new, exact[0][i])):
            stored = unpack(blob, '<f8', 96, 3, 2)
            np.testing.assert_allclose(stored, delta, rtol=0., atol=1e-10)
            code = windows(masks, delta)
            require(code == windows(masks, stored))
            codes.append(code)
        data, = vectors.execute('SELECT data FROM estimates'+clause, key).fetchone()
        target = unpack(data, '<f8', 96, 4, 7)[:, :3, 4:6]
        result, z, primary = compare(*codes, rays, (relative[0], relative[i]), present, target, i == 0)
        np.testing.assert_allclose(z, unpack(distances, '<f8', *shape), atol=1e-8, rtol=0.)
        check.update((name, *v) for v in primary)
        outcomes.append(result)
    baseline, _ = ellipses.visit(*dbs, view)
    require(check == baseline)
    return [sum(group, ()) for group in zip(*outcomes, strict=True)], slots, present


def exposures(first, slots, present):
    """Use a frame once across streams sharing a history, support and cutoff."""
    k = int(first)-2
    require(k in (4, 8, 12) and slots.shape == present.shape == (12,))
    prefix = slots[:k][present[:k]]
    block = slots[k-4:k][present[k-4:k]]
    require(len(block) >= 2 and np.all(prefix >= 0) and np.all(np.diff(prefix) > 0))
    return prefix, block


def reconstruct(root):
    # Reconcile the complete set of first-warning cells and passage margins before changing points.
    for name, rows in zip((prior.TABLE, prior.GROUPS), ellipses.reconstruct(root), strict=True):
        require(read(name) == [{k: str(v) for k, v in row.items()} for row in rows])
    counts, recordings, histories = defaultdict(Counter), defaultdict(Counter), defaultdict(set)
    uses = Counter()
    with (checked_archives(root) as (dbs, views, stop),
          archive(root/'projection-anchors-v1.sqlite') as anchors,
          archive(root/'pixel-clock-v1.sqlite') as radio):
        verify(dbs, views, anchors, radio, root)
        for view, passage, *_ in views:
            stop()
            keys, slots, present = visit(dbs, anchors, radio, view, passage)
            prefix, block = Counter(), Counter()
            for h, row in enumerate(keys):
                validation(row)
                counts[passage][row] += 1
                if all(flags(row)):
                    recordings[passage][view] += 1
                    histories[passage].add(h)
                    if len(set(row[::4])) == 1:
                        a, b = exposures(row[0], slots[h], present[h])
                        prefix.update(a)
                        block.update(b)
            uses.update((prefix[s], block[s]) for s in prefix)
    require(len(counts) == 9)
    selected, = (p for p, rows in counts.items()
                 if all(sum(n*flags(key)[j] for key, n in rows.items()) == 96 for j in range(3)))
    cells, summaries = [], []
    for subset in SETS:
        joined, freq, distinct = Counter(), Counter(), 0
        for p in counts:
            if (p == selected) == (subset == SETS[0]):
                joined.update(counts[p])
                freq.update(recordings[p])
                distinct += len(histories[p])
        cells.extend(dict(zip(KEYS, (subset, *key), strict=True), encounters=n)
                     for key, n in sorted(joined.items()))
        summaries.append(dict(subset=subset, triples=freq.total(), recordings=len(freq), histories=distinct,
                              max_per_recording=max(freq.values(), default=0)))
    return cells, summaries, [dict(prefix_uses=a, block_uses=b, exposures=n) for (a, b), n in sorted(uses.items())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh directory for aggregate counts')
    args = parser.parse_args()
    data = reconstruct(args.archives)
    report(*data)
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, GROUPS, USES), data, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            require(read(name) == [{k: str(v) for k, v in row.items()} for row in rows])


if __name__ == '__main__':
    main()
