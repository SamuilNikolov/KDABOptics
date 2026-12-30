"""Bound the paired age effect while keeping frame selection common across ages."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_age_pairs import ARMS, CUT, MISSING, OFFSETS, compare, summarize
from .projection_jitter import count_choices, products, score
from .projection_jitter_study import FIELDS as PRIOR
from .report_projection import CASES
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE changes(id INTEGER PRIMARY KEY REFERENCES views,choices BLOB,full BLOB,
 included BLOB,gains BLOB,losses BLOB,common BLOB,base BLOB,older BLOB);
"""
FIELDS = ('choices', 'full', 'included', 'gains', 'losses', 'common', 'base', 'older')


def replay(previous, timing, optical, radio, lens, i, passage):
    n = DRAWS*3
    points = np.full((480, 2), np.nan)
    for s, x, y in optical.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[s] = x, y
    masks, deltas = [], []
    shape = len(OFFSETS), len(ARMS), n
    for name in ('shared', 'late100'):
        blobs = timing.execute('SELECT slots,reason,delta,mask FROM comparisons WHERE id=? AND clock=?',
                               (i, name)).fetchone()
        age, kept, scenarios = packets(radio, passage, name)
        if name == 'shared':
            original = blobs[:2], age, kept
            slots = unpack(blobs[0], (len(OFFSETS), n, 4), '<i2')
            rows, starts, choices, common = products(slots)
        else:
            if original[0] != blobs[:2]:
                raise ValueError('timing selections changed')
            np.testing.assert_array_equal(original[1], age)
            np.testing.assert_array_equal(original[2], kept)
        uv, inside = lens.project(scenarios[[CASES.index(arm) for arm in ARMS]])
        mask, delta = score(rows, choices, points, uv.reshape(len(ARMS), n, 4, 2),
                            inside.reshape(len(ARMS), n, 4), lens.f)
        np.testing.assert_array_equal(mask[:, common].swapaxes(0, 1), unpack(blobs[3], shape, 'u1'))
        reference = unpack(blobs[2], (*shape, 2), '<f8')
        current = delta[:, common].swapaxes(0, 1)
        np.testing.assert_allclose(current, reference, rtol=0., atol=1.e-10)
        np.testing.assert_array_equal(np.linalg.norm(current, axis=-1) >= CUT,
                                      np.linalg.norm(reference, axis=-1) >= CUT)
        earlier = previous.execute('SELECT * FROM windows WHERE id=? AND clock=?', (i, name)).fetchone()
        calculated = count_choices(mask, delta, starts, common)
        for key, blob in zip(PRIOR, earlier[2:], strict=True):
            np.testing.assert_array_equal(calculated[key], unpack(blob, (len(ARMS), n), 'u1'))
        masks.append(mask)
        deltas.append(delta)
    return compare(np.stack(masks), np.stack(deltas), starts, common)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as previous, read(a.retiming) as timing,
          read(a.original) as optical, read(a.clock) as radio):
        prior = inherit(db, previous, 'projection_jitter_v1',
                        dict(arms=ARMS, offsets=OFFSETS, cut=CUT, fields=FIELDS,
                             dtype='i1', missing=MISSING, sign='late100 minus shared',
                             common_shape=[len(ARMS), len(OFFSETS), DRAWS, 3]),
                        ('original', 'clock', 'projection_jitter', 'projection_jitter_study',
                         'projection_retiming', 'projection_anchors', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['retiming']
                or meta(optical)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or tuple(prior['settings']['fields']) != PRIOR):
            raise ValueError('incompatible prior studies')
        for profile in ('guarded', 'bundled'):
            views = previous.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[4] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
            records = []
            for i, g, cfg, _, sig in views:
                stop()
                camera, = optical.execute("""SELECT camera FROM views
                    WHERE id=? AND passage=? AND config=? AND profile=? AND signature=?""",
                    (i, g, cfg, profile, sig)).fetchone()
                data = replay(previous, timing, optical, radio, lens_from_record(json.loads(camera), 0, True), i, g)
                if data['choices'].max() > 127:
                    raise ValueError('choice count outside storage range')
                db.execute('INSERT INTO changes VALUES (?,?,?,?,?,?,?,?,?)',
                           (i, *(pack(data[key], 'i1') for key in FIELDS)))
                records.append(data)
            rows.extend(summarize(profile, groups, records))
            db.commit()
            print('Checked', profile, flush=True)
        if len(rows) != 10 or db.execute('SELECT count(*) FROM changes').fetchone()[0] != 110:
            raise ValueError('incomplete age comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_age_pairs_v1', ('source', 'retiming', 'original', 'clock'),
            ('projection_age_pairs', 'projection_age_pairs_study', 'projection_jitter',
             'projection_jitter_study', 'projection_retiming', 'projection_anchors',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
