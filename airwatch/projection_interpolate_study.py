"""Compare exact, bracketed and nearest anchors on unchanged optical track selections."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import RECEIPTS
from .projection_frame_tie import MODES as PRIOR, RATE
from .projection_interpolate import ARMS, KINDS, MODES, endpoints, positions, summarize
from .projection_interval import BITS, CUT
from .report_projection import CASES, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,query BLOB,ends BLOB,weight BLOB,kind BLOB,
 delta BLOB,mask BLOB,code BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, prior, original, radio, row, clock):
    i, passage, *_, camera, track = row
    if row[:-2] != prior.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone():
        raise ValueError('recording mismatch')
    lens = lens_from_record(json.loads(camera), 0, True)
    observations = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot',
                                    (i,)).fetchall()
    points = np.full((480, 2), np.nan)
    slots = np.array([s for s, _, _ in observations], int)
    points[slots] = np.array([(x, y) for _, x, y in observations]).reshape(-1, 2)
    age, kept, scenarios = packets(radio, passage, clock)
    receipts = np.broadcast_to(np.rint(RECEIPTS*RATE).astype(int), age.shape)
    data = prior.execute('SELECT query,slots,delta,mask,code FROM results WHERE id=? AND clock=?',
                         (i, clock)).fetchone()
    query = unpack(data[0], age.shape, '<i2').astype(int)
    np.testing.assert_allclose(query, receipts-age*RATE, rtol=0., atol=1e-10)
    ends, weight, kind = endpoints(slots, query, receipts, kept, track is not None)
    np.testing.assert_array_equal(ends[:2, ..., 0], unpack(data[1], (len(PRIOR), *age.shape), '<i2')[:2])
    xy = positions(points, ends, weight)
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    residuals = [evaluate(lens, reports, pt, ~np.isfinite(w))[:2]
                 for pt, w in zip(xy, weight, strict=True)]
    delta, mask = (np.stack(block) for block in zip(*residuals, strict=True))
    code = np.where(BITS[mask] >= 2, 1+(np.linalg.norm(delta, axis=-1) >= CUT), 0).astype('u1')
    for array, dtype, blob in zip((delta, mask, code), ('<f8', 'u1', 'u1'), data[2:], strict=True):
        np.testing.assert_array_equal(array[:2], unpack(blob, (len(PRIOR), *array.shape[1:]), dtype)[:2])
    arrays = query, ends, weight, kind, delta, mask, code
    types = '<i2', '<i2', '<f8', 'u1', '<f8', 'u1', 'u1'
    db.execute('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?)',
               (i, clock, *(pack(x, t) for x, t in zip(arrays, types, strict=True))))
    return kind, mask, code


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.ties) as prior:
        settings = dict(arms=ARMS, modes=MODES, rate=RATE, kinds=KINDS, cut=CUT, draws=96, numpy=np.__version__,
                        layout='ends and later weight by mode, draw, slot. delta, mask, code by mode, arm, draw, window',
                        units='query in ticks, ends in frame indices, missing -1 and weight NaN')
        base = inherit(db, prior, 'projection_frame_tie_v1', settings,
                       ('original', 'clock', 'projection_frame_tie', 'projection_frame_tie_study',
                        'projection_interval', 'report_projection', 'report_projection_study', 'pixel_clock',
                        'turn_study'))
        if (base['settings']['arms'] != list(map(list, ARMS)) or base['settings']['modes'] != list(PRIOR)
                or base['settings']['rate'] != RATE or base['settings']['cut'] != CUT
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible archive settings')
        views = original.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,track FROM views
                                 WHERE profile='guarded' ORDER BY id""").fetchall()
        groups = np.array([x[1] for x in views])
        if len(views) != 55 or len(set(groups)) != 9:
            raise ValueError('invalid panel')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', (v[:-2] for v in views))
        for name in ('shared', 'late100'):
            sample = []
            for view in views:
                stop()
                sample.append(visit(db, prior, original, radio, view, name))
            records = [np.stack(x) for x in zip(*sample, strict=True)]
            rows.extend(summarize(name, *records, groups))
            db.commit()
        if len(rows) != 40:
            raise ValueError('missing results')


if __name__ == '__main__':
    execute(__doc__, 'projection_interpolate_v1', ('ties', 'clock', 'original'),
            ('projection_interpolate', 'projection_interpolate_study', 'projection_frame_tie',
             'projection_frame_tie_study', 'projection_interval', 'projection_anchors', 'projection_retiming',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
