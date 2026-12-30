"""Check recorded decisions and substitute simulation-only anchors on identical frames."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, GRID
from .projection_anchors import ARMS, SHAPE, images, replace, summarize
from .report_projection import CASES, CLOCKS, CUT, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE exposures(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,audit BLOB,
 measured BLOB,reference BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,concern BLOB,
 measured BLOB,reference BLOB,PRIMARY KEY(id,clock,axis,shift),
 FOREIGN KEY(id,clock) REFERENCES exposures) WITHOUT ROWID;
"""


def visit(db, src, vec, radio, i, passage, config, camera, clock):
    lens = lens_from_record(json.loads(camera), 0, True)
    trajectory = np.asarray(vec.execute(
        'SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick', (config,)).fetchall())
    np.testing.assert_allclose(trajectory[:, 0], GRID, rtol=0., atol=1.e-7)
    obs = {s: (x, y, w) for s, x, y, w in src.execute(
        'SELECT slot,ax,ay,width FROM observations WHERE id=?', (i,))}
    record = src.execute('SELECT slots,reason,audit FROM checks WHERE id=? AND clock=?',
                         (i, clock)).fetchone()
    slots = unpack(record[0], SHAPE, '<i2')
    reason = unpack(record[1], SHAPE, 'u1')
    anchors, reference, audit = images(lens, slots, reason, obs, trajectory[:, 1:])
    np.testing.assert_array_equal(audit, unpack(record[2], SHAPE, 'u1'))
    db.execute('INSERT INTO exposures VALUES (?,?,?,?,?,?,?)',
               (i, clock, *record, pack(anchors, '<f8'), pack(reference, '<f8')))
    _, retained, reports = packets(radio, passage, clock)
    np.testing.assert_array_equal(retained, reason != 1)
    reports = reports[[CASES.index(arm) for arm in ARMS]]
    observed, support = evaluate(lens, reports, anchors, reason)[:2]
    oracle, same = evaluate(lens, reports, reference, reason)[:2]
    np.testing.assert_array_equal(support, same)
    result = []
    for k, (axis, m) in enumerate(ARMS):
        blobs = src.execute('SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                            (i, clock, axis, m)).fetchone()
        delta = unpack(blobs[0], (DRAWS, 3, 2), '<f8')
        mask = unpack(blobs[1], (DRAWS, 3), 'u1')
        np.testing.assert_array_equal(mask, support[k])
        np.testing.assert_allclose(delta, observed[k], atol=1.e-10, rtol=0.)
        new, concern = replace(delta, mask, anchors-reference, audit, lens.f)
        np.testing.assert_allclose(new, oracle[k], rtol=0., atol=1.e-10)
        for x, y in ((delta, observed[k]), (new, oracle[k])):
            np.testing.assert_array_equal(np.linalg.norm(x, axis=-1) >= CUT,
                                          np.linalg.norm(y, axis=-1) >= CUT)
        db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)',
                   (i, clock, axis, m, blobs[1], pack(concern, 'u1'), blobs[0], pack(new, '<f8')))
        result.append((delta, new, mask, concern))
    return tuple(np.stack(data) for data in zip(*result, strict=True))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.vectors) as vec, read(a.clock) as radio:
        prior = inherit(db, src, 'report_projection_v1',
                        dict(arms=ARMS, clocks=CLOCKS, cut=CUT, direction='reference minus measured'),
                        ('vectors', 'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['clock']
                or prior['parent']['grid']['parent']['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')
                or prior['settings']['cut'] != CUT or prior['settings']['draws'] != DRAWS):
            raise ValueError('incompatible archived implementation or packets')
        for profile in ('guarded', 'bundled'):
            views = src.execute('SELECT id,passage,config,camera,signature FROM views WHERE profile=? ORDER BY id',
                                (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[4] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)',
                           ((i, p, k, profile, sig) for i, p, k, _, sig in views))
            for clock in CLOCKS:
                records = []
                for i, passage, config, camera, _ in views:
                    stop()
                    records.append(visit(db, src, vec, radio, i, passage, config, camera, clock))
                rows.extend(summarize(profile, clock, groups, records))
                db.commit()
                print('Verified', profile, clock, flush=True)
        if len(rows) != 120 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 2200:
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_anchors_v1', ('source', 'vectors', 'clock'),
            ('projection_anchors', 'projection_anchors_study', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
