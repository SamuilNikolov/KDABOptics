"""Reproject the same positions and compare exact midpoint conventions without changing tracks."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import RECEIPTS
from .projection_frame_tie import ARMS, MODES, RATE, choices, summarize
from .projection_interval import BITS, CUT, WIDE
from .report_projection import CASES, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,query BLOB,slots BLOB,delta BLOB,mask BLOB,code BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, interval, original, radio, row, clock):
    i, passage, *_, camera = row
    if row[:-1] != interval.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone():
        raise ValueError('recording mismatch')
    lens = lens_from_record(json.loads(camera), 0, True)
    observations = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot',
                                    (i,)).fetchall()
    points = np.full((480, 2), np.nan)
    slots = np.array([s for s, _, _ in observations], int)
    points[slots] = np.array([(x, y) for _, x, y in observations]).reshape(-1, 2)
    age, kept, scenarios = packets(radio, passage, clock)
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    receipts = np.broadcast_to(np.rint(RECEIPTS*RATE).astype(int), age.shape)
    query = np.rint(receipts-age*RATE).astype(int)
    if np.any(query % 6) or not np.allclose(query, receipts-age*RATE, rtol=0., atol=1e-10):
        raise ValueError('off-grid corrections')
    chosen = choices(slots, query, receipts, kept)
    tied = chosen[0] != chosen[1]
    if np.any(2*query[tied] != 8*(chosen[0]+chosen[1])[tied]):
        raise ValueError('changed frame outside exact midpoint')
    lost = (chosen[1] >= 0) & (chosen[2] < 0)
    if np.any((query-8*chosen[1])[lost] != 12):
        raise ValueError('changed pairing outside tolerance boundary')
    data = interval.execute('SELECT slots,reason,delta,mask,codes FROM comparisons WHERE id=? AND clock=?',
                            (i, clock)).fetchone()
    reason = unpack(data[1], (len(WIDE), 96, 12), 'u1')
    index = [WIDE.index(0), WIDE.index(0), WIDE.index(1)]
    deltas, masks = [], []
    for z, k in enumerate(index):
        ok = chosen[z] >= 0
        np.testing.assert_array_equal(ok, reason[k] == 0)
        xy = np.where(ok[..., None], points[chosen[z]], np.nan)
        d, m = evaluate(lens, reports, xy, reason[k])[:2]
        deltas.append(d)
        masks.append(m)
    delta, mask = np.stack(deltas), np.stack(masks)
    code = np.where(BITS[mask] >= 2, 1+(np.linalg.norm(delta, axis=-1) >= CUT), 0).astype('u1')
    arrays = chosen, delta, mask, code
    types = '<i2', '<f8', 'u1', 'u1'
    for array, dtype, blob in zip(arrays, types, (data[0], *data[2:]), strict=True):
        prior = unpack(blob, (len(WIDE), *array.shape[1:]), dtype)
        np.testing.assert_array_equal(array[[0, 2]], prior[[index[0], index[2]]])
    db.execute('INSERT INTO results VALUES (?,?,?,?,?,?,?)',
               (i, clock, pack(query, '<i2'), *(pack(x, t) for x, t in zip(arrays, types, strict=True))))
    return chosen, mask, code


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.interval) as prior:
        settings = dict(arms=ARMS, modes=MODES, rate=RATE, cut=CUT, draws=96, numpy=np.__version__,
                        layout='mode, arm, draw, window for delta (two components), mask and code')
        base = inherit(db, prior, 'projection_interval_v1', settings,
                       ('original', 'clock', 'projection_interval', 'projection_interval_study',
                        'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (base['settings']['arms'] != list(map(list, ARMS)) or base['settings']['offsets'] != list(WIDE)
                or base['settings']['ticks_per_s'] != RATE or base['settings']['cut'] != CUT
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible archive settings')
        views = original.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera FROM views
                                 WHERE profile='guarded' ORDER BY id""").fetchall()
        groups = np.array([x[1] for x in views])
        if len(views) != 55 or len(set(groups)) != 9:
            raise ValueError('invalid panel')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', (v[:-1] for v in views))
        for name in ('shared', 'late100'):
            sample = []
            for view in views:
                stop()
                sample.append(visit(db, prior, original, radio, view, name))
            records = [np.stack(x) for x in zip(*sample, strict=True)]
            rows.extend(summarize(name, *records, groups))
            db.commit()
        if len(rows) != 10:
            raise ValueError('missing results')


if __name__ == '__main__':
    execute(__doc__, 'projection_frame_tie_v1', ('interval', 'clock', 'original'),
            ('projection_frame_tie', 'projection_frame_tie_study', 'projection_interval',
             'projection_interval_study', 'projection_anchors', 'projection_retiming', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
