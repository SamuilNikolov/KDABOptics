"""Measure signed report distance to the horizontal camera bearing on the original masks."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_bearing import estimate, horizontal, summarize
from .report_projection import CASES, CLOCKS, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


ARMS = tuple(k for k in CASES if abs(k[1]) in (0, 25))
SHAPE = (DRAWS, 12)
DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,sky TEXT,profile TEXT,signature TEXT);
CREATE TABLE exposures(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,bearings BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
CREATE TABLE measurements(id INTEGER,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,z_m BLOB,radial_m BLOB,
 signed_m BLOB,PRIMARY KEY(id,clock,axis,shift),FOREIGN KEY(id,clock) REFERENCES exposures) WITHOUT ROWID;
"""


def visit(db, src, radio, i, passage, camera, clock):
    lens = lens_from_record(json.loads(camera), 0, True)
    slot_data, reasons = src.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?',
                                     (i, clock)).fetchone()
    slots = unpack(slot_data, SHAPE, '<i2')
    codes = unpack(reasons, SHAPE, 'u1')
    valid = codes == 0
    np.testing.assert_array_equal(valid, slots >= 0)
    obs = dict((s, (x, y)) for s, x, y in src.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)))
    xy = np.full((*SHAPE, 2), np.nan)
    if valid.any():
        xy[valid] = [obs[s] for s in slots[valid]]
    bearings = horizontal(lens, xy)
    db.execute('INSERT INTO exposures VALUES (?,?,?,?,?)', (i, clock, slot_data, reasons, pack(bearings, '<f8')))
    _, retained, reports = packets(radio, passage, clock)
    np.testing.assert_array_equal(retained, codes != 1)
    reports = reports[[CASES.index(arm) for arm in ARMS]]
    delta, masks = evaluate(lens, reports, xy, codes)[:2]
    items = {}
    for j, (axis, m) in enumerate(ARMS):
        old, mask_data = src.execute('SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                                     (i, clock, axis, m)).fetchone()
        np.testing.assert_allclose(unpack(old, (DRAWS, 3, 2), '<f8'), delta[j], atol=1.e-10, rtol=0)
        np.testing.assert_array_equal(unpack(mask_data, (DRAWS, 3), 'u1'), masks[j])
        size = DRAWS, 3, 4, 2
        z, radial, signed = estimate(bearings.reshape(size),
                                     (reports[j, ..., :2]-lens.eye[:2]).reshape(size), masks[j])
        db.execute('INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?)',
                   (i, clock, axis, m, mask_data, pack(z, '<f8'), pack(radial, '<f8'), pack(signed, '<f8')))
        items[axis, m] = masks[j], radial, signed
    return items


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.clock) as radio:
        prior = inherit(db, src, 'report_projection_v1',
                        dict(arms=ARMS, clocks=CLOCKS, units='m', positive='right on near-radial motion'),
                        ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['clock']
                or prior['parent']['grid']['parent']['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')
                or prior['settings']['draws'] != DRAWS):
            raise ValueError('incompatible implementation or reports')
        for profile in ('guarded', 'bundled'):
            views = src.execute('SELECT id,passage,config,sky,profile,signature,camera FROM views '
                                'WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[5] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', (v[:-1] for v in views))
            for clock in CLOCKS:
                records = []
                for i, passage, *_, camera in views:
                    stop()
                    records.append(visit(db, src, radio, i, passage, camera, clock))
                arrays = {arm: tuple(np.stack(x) for x in zip(*(r[arm] for r in records), strict=True))
                          for arm in ARMS}
                for arm in ARMS:
                    rows.append(summarize(profile, clock, arm, groups, arrays[arm], arrays[ARMS[0]]))
                db.commit()
                print('Verified', profile, clock, flush=True)
        if len(rows) != 40 or db.execute('SELECT count(*) FROM measurements').fetchone()[0] != 2200:
            raise ValueError('incomplete bearing results')


if __name__ == '__main__':
    execute(__doc__, 'projection_bearing_v1', ('source', 'clock'),
            ('projection_bearing', 'projection_bearing_study', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
