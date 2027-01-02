"""Reduce three private simulated replay archives to frequencies and aggregate counts."""
import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import sqlite3
import zlib

import numpy as np

from .projection_concentration import ENDPOINTS, GROUPS, HIST, PARTS, RUNS, calculate, partition


def open_archive(path):
    return closing(sqlite3.connect(path.resolve(strict=True).as_uri()+'?mode=ro', uri=True))


def study(db):
    return json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])


def unpack(blob, dtype, *shape):
    return np.frombuffer(zlib.decompress(blob), dtype=dtype).reshape(shape)


def count_one(original, mix, key, passage, code, mask):
    """Check original residuals before counting identical report memberships."""
    shape = (3, RUNS+1, 96, 3)
    codes = unpack(code, 'u1', *shape)
    masks = unpack(mask, 'u1', *shape)
    if np.any(masks != masks[:1]) or masks.max() > 15 or codes.max() > 2:
        raise ValueError('incompatible reports')
    bits = np.array([x.bit_count() for x in range(16)])
    np.testing.assert_array_equal(codes > 0, bits[masks] >= 2)
    for i, (axis, shift) in enumerate((('control', 0), ('along', 25), ('right', 25))):
        delta, used = original.execute("""SELECT delta,pairs FROM trials JOIN views USING(id)
            WHERE id=? AND passage=? AND profile='guarded' AND clock='shared' AND axis=? AND shift=?""",
                                       (key, passage, axis, shift)).fetchone()
        np.testing.assert_array_equal(masks[i, 0], unpack(used, 'u1', 96, 3))
        residual = unpack(delta, '<f8', 96, 3, 2)
        valid = codes[i, 0] > 0
        np.testing.assert_array_equal(np.isfinite(residual), np.repeat(valid[..., None], 2, axis=2))
        warned = np.sum(residual**2, axis=2) >= 25.
        np.testing.assert_array_equal(warned, codes[i, 0] == 2)

    base, forward, right = codes
    quiet = base == 1
    if np.any(quiet & (right != 2)):
        raise ValueError('a quiet control did not warn rightward')
    events = np.stack((base == 2, quiet & (forward == 2), quiet, quiet & (forward == 1)))
    support = np.stack((base > 0, quiet, quiet, quiet))
    # Aggregate by block within a recording before combining recordings.
    groups = np.stack((events.sum(axis=2), support.sum(axis=2)), axis=-1)
    prior = mix.execute("""SELECT replicate, unavailable, control_warning, neither, along_only,
                         right_only, both FROM joint JOIN views USING(id)
                         WHERE id=? AND passage=? AND clock='shared' ORDER BY replicate""",
                        (key, passage)).fetchall()
    counts = groups.sum(axis=2)
    expected = np.column_stack((np.arange(RUNS+1), 288-counts[0,:,1], counts[0,:,0],
                                np.zeros((RUNS+1, 2), dtype=int), counts[3,:,0], counts[1,:,0]))
    np.testing.assert_array_equal(np.asarray(prior), expected)
    return groups


def extract(original, repeats, mix):
    if (study(original), study(repeats), study(mix)) != (
            'report_projection_v1', 'projection_repeats_v1', 'projection_mix_v1'):
        raise ValueError('unexpected archives')
    records = []
    passages = {}
    for key, passage, code, mask in repeats.execute("""SELECT id,passage,code,mask
            FROM views JOIN outcomes USING(id) WHERE clock='shared' ORDER BY id"""):
        result = count_one(original, mix, key, passage, code, mask)
        records.append(result)
        passages[passage] = passages.get(passage, 0) + result.sum(axis=2)
    if len(records) != 55 or len(passages) != 9:
        raise ValueError('incomplete panel')
    levels = dict(block=np.concatenate(records, axis=2),
                  recording=np.stack(records).sum(axis=3).transpose(1, 2, 0, 3),
                  passage=np.stack(list(passages.values()), axis=2))
    hist, parts = [], []
    for unit, size in GROUPS.items():
        for endpoint, array in zip(ENDPOINTS, levels[unit], strict=True):
            if array.shape != (RUNS+1, size, 2):
                raise ValueError('invalid aggregation')
            values = array.transpose(1, 0, 2).tolist()
            freq, subsets = partition(values)
            for x, n in sorted(freq.items()):
                hist.append(dict(unit=unit, endpoint=endpoint, events=x, groups=n))
            for subset in subsets:
                parts.append(dict(unit=unit, endpoint=endpoint, **subset))
    calculate(hist, parts)
    return hist, parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('original', 'repeats', 'mix', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with (open_archive(args.original) as original, open_archive(args.repeats) as repeats,
          open_archive(args.mix) as mix):
        hist, parts = extract(original, repeats, mix)
    args.output.mkdir()
    for path, rows in ((HIST, hist), (PARTS, parts)):
        with (args.output/path.name).open('x', encoding='utf8', newline='') as stream:
            out = csv.DictWriter(stream, fieldnames=tuple(rows[0]), lineterminator='\n')
            out.writeheader()
            out.writerows(rows)


if __name__ == '__main__':
    main()
