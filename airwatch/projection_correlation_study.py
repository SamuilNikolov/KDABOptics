"""Reproject matched 1 Hz positions under three temporal error correlations."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_correlation import ARMS, CUT, LEVELS, histories, summarize
from .report_projection import CLOCKS, evaluate, inject
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE errors(passage INTEGER PRIMARY KEY,innovations BLOB,position_errors BLOB);
CREATE TABLE checks(id INTEGER REFERENCES views,clock TEXT,masks BLOB,residuals BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, parent, radio, lens, i, passage, name, errors):
    key = i, name
    point, code = parent.execute('SELECT measured,reason FROM exposures WHERE id=? AND clock=?',
                                 key).fetchone()
    xy = unpack(point, (96, 12, 2), '<f8')
    reason = unpack(code, (96, 12), 'u1')
    pos, unit = radio.execute('SELECT reported,unit FROM packets WHERE passage=? AND scenario=?',
                              (passage, CLOCKS[name][0])).fetchone()
    xyz = unpack(pos, (96, 12, 4), '<f8')[..., :3]
    course = unpack(unit, (96, 12, 2), '<f8')
    altered = xyz+(errors-errors[0])
    inputs = np.concatenate([inject(report, course, ARMS) for report in altered])
    delta, mask = evaluate(lens, inputs, xy, reason)[:2]
    shape = (len(LEVELS), len(ARMS), 96, 3)
    mask, delta = mask.reshape(shape), delta.reshape(*shape, 2)
    for j, arm in enumerate(ARMS):
        m, x = parent.execute("""SELECT mask,measured FROM decisions WHERE id=? AND clock=?
            AND axis=? AND shift=?""", (*key, *arm)).fetchone()
        old = unpack(x, (96, 3, 2), '<f8')
        np.testing.assert_array_equal(mask[0, j], unpack(m, (96, 3), 'u1'))
        np.testing.assert_allclose(delta[0, j], old, rtol=0., atol=1e-10)
        np.testing.assert_array_equal(np.linalg.norm(delta[0, j], axis=-1) >= CUT,
                                      np.linalg.norm(old, axis=-1) >= CUT)
    db.execute('INSERT INTO checks VALUES (?,?,?,?)', (*key, pack(mask, 'u1'), pack(delta, '<f8')))
    return mask, delta


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.anchors) as parent, read(a.source) as source, read(a.clock) as radio:
        prior = inherit(db, parent, 'projection_anchors_v1',
                        dict(arms=ARMS, rho=LEVELS, cut=CUT, clocks=CLOCKS, mask_shape=[3, 5, 96, 3],
                             units='1000 pixels / focal length', noise_units='m', numpy=np.__version__),
                        ('source', 'clock', 'projection_anchors', 'report_projection', 'pixel_clock', 'turn_study'))
        if (prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or prior['settings']['arms'] != list(map(list, ARMS)) or prior['settings']['cut'] != CUT):
            raise ValueError('incompatible original panel')
        models = {}
        for g, noise in radio.execute('SELECT id,noise FROM passages'):
            stop()
            draws, models[g] = histories(g, unpack(noise, (96, 12, 4), '<f8'))
            db.execute('INSERT INTO errors VALUES (?,?,?)', (g, pack(draws, '<f8'), pack(models[g], '<f8')))
        for profile in ('guarded', 'bundled'):
            views = source.execute("""SELECT id,passage,config,profile,signature,seed,camera FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5 or set(groups) != set(models):
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', [v[:6] for v in views])
            for name in CLOCKS:
                records = []
                for i, g, *_, camera in views:
                    stop()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    records.append(visit(db, parent, radio, lens, i, g, name, models[g]))
                masks, residuals = (np.stack(items, axis=2) for items in zip(*records, strict=True))
                rows.extend(summarize(profile, name, masks, residuals, groups, seeds))
                db.commit()
        if len(rows) != 120 or db.execute('SELECT count(*) FROM checks').fetchone()[0] != 440:
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_correlation_v1', ('anchors', 'source', 'clock'),
            ('projection_correlation', 'projection_correlation_study', 'pixel_clock', 'projection_terms',
             'projection_anchors', 'report_projection', 'turn_study'), run)
