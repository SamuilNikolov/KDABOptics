"""Reduce the two private simulated archives to anonymous paired decision counts."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .projection_anchor_groups import BITS, STATES, calculate
from .projection_concentration import HIST, ranks, read
from .projection_concentration_study import open_archive, study, unpack


def check_recording(source, anchors, key, focal):
    data = anchors.execute("""SELECT measured,reference,audit FROM exposures
        WHERE id=? AND clock='shared'""", (key,)).fetchone()
    xy, truth = (unpack(b, '<f8', 288, 4, 2) for b in data[:2])
    audit = unpack(data[2], 'u1', 288, 4)
    if not np.isfinite(focal) or focal <= 0 or np.any(audit > 2):
        raise ValueError('invalid calibration or proximity flag')

    answers = []
    first = None
    for axis, shift in [('control', 0), ('along', 25), ('right', 25)]:
        args = (key, axis, shift)
        delta, used = source.execute("""SELECT delta,pairs FROM trials WHERE id=?
            AND clock='shared' AND axis=? AND shift=?""", args).fetchone()
        meas, ref, mask, concern = anchors.execute("""SELECT measured,reference,mask,concern
            FROM decisions WHERE id=? AND clock='shared' AND axis=? AND shift=?""", args).fetchone()
        original = unpack(delta, '<f8', 288, 2)
        expected = unpack(ref, '<f8', 288, 2)
        bits = unpack(used, 'u1', 288)
        np.testing.assert_array_equal(original, unpack(meas, '<f8', 288, 2))
        np.testing.assert_array_equal(bits, unpack(mask, 'u1', 288))
        if first is None:
            first = bits
        np.testing.assert_array_equal(first, bits)
        chosen = (bits[:, None] & [1, 2, 4, 8]) > 0
        if bits.max() > 15 or np.any(chosen & (audit == 0)):
            raise ValueError('invalid exposure membership')
        count = chosen.sum(axis=1)
        valid = count >= 2
        flagged = valid & np.any(chosen & (audit == 2), axis=1)
        np.testing.assert_array_equal(flagged, unpack(concern, 'u1', 288))
        for delta in (original, expected):
            if not np.isnan(delta[~valid]).all() or not np.isfinite(delta[valid]).all():
                raise ValueError('invalid residual support')
        offset = np.where(chosen[..., None], xy-truth, 0).sum(axis=1)[valid]
        predicted = original[valid]+offset*(1000/focal)/count[valid, None]
        np.testing.assert_allclose(predicted, expected[valid], atol=1e-10, rtol=0)
        observed = np.sum(original[valid]**2, axis=1) >= 25.
        substituted = np.sum(predicted**2, axis=1) >= 25.
        np.testing.assert_array_equal(substituted, np.sum(expected[valid]**2, axis=1) >= 25.)
        if axis == 'right':
            if not (observed.all() and substituted.all()):
                raise ValueError('rightward consistency check failed')
        else:
            answers.extend((observed, substituted))
    # Eligibility, exposure choice and distant-anchor flags were identical for all arms.
    decisions = np.column_stack(answers).astype(int)
    return decisions, flagged[valid]


def aggregate(records):
    old = read(HIST)
    rows = []
    for ranking in ('control', 'forward'):
        counts = []
        for flags, _ in records:
            m, _, a, _ = flags.T
            events = m if ranking == 'control' else (m == 0) & (a == 1)
            counts.append(int(events.sum()))
        hist = Counter(counts)
        expected = {int(r['events']): int(r['groups']) for r in old
                    if r['unit'] == 'recording' and r['endpoint'] == ranking}
        if hist != expected:
            raise ValueError('incorrect recording distribution')
        cutoff = ranks(hist)['cutoff']
        for part in ('selected', 'other'):
            counts_all, counts_far = Counter(), Counter()
            for n, (flags, far) in zip(counts, records, strict=True):
                if (n >= cutoff) == (part == 'selected'):
                    counts_all.update(map(tuple, flags.tolist()))
                    counts_far.update(map(tuple, flags[far].tolist()))
            for state in STATES:
                rows.append(dict(ranking=ranking, part=part, **dict(zip(BITS, state)),
                                 windows=counts_all[state], flagged=counts_far[state]))
    calculate(rows)
    return rows


def extract(source, anchors):
    if (study(source), study(anchors)) != ('report_projection_v1', 'projection_anchors_v1'):
        raise ValueError('unexpected archive')
    query = "SELECT id,passage,signature FROM views WHERE profile='guarded' ORDER BY id"
    keys = source.execute(query).fetchall()
    if (keys != anchors.execute(query).fetchall() or len(keys) != 55
            or len({k[1] for k in keys}) != 9 or len({k[2] for k in keys}) != 55):
        raise ValueError('different panels')
    records = []
    for key, _, _ in keys:
        camera, = source.execute('SELECT camera FROM views WHERE id=?', (key,)).fetchone()
        focal = lens_from_record(json.loads(camera), 0, True).f
        records.append(check_recording(source, anchors, key, focal))
    return aggregate(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'anchors', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with open_archive(args.original) as source, open_archive(args.anchors) as anchors:
        rows = extract(source, anchors)
    with args.output.open('x', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
