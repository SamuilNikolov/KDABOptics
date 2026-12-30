"""Predict report-induced uncertainty on the original complete unshifted histories."""
import json

import numpy as np

from .distinct_study import read
from .pixel_clock import noise
from .projection_vector_covariance import FIELDS, LIMIT, RHO, RULES, SIGMA, compare, summarize
from .projection_vector_limits import unit
from .report_projection import CLOCKS
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE controls(id INTEGER REFERENCES views,clock TEXT,stage TEXT,mask BLOB,data BLOB,
 PRIMARY KEY(id,clock,stage)) WITHOUT ROWID;
"""


def visit(db, parent, bearings, radio, i, passage, eye, name):
    key = i, name
    m, axis, fits = parent.execute('SELECT mask,axis,fits FROM controls WHERE id=? AND clock=?', key).fetchone()
    mask = unpack(m, (96, 3), 'u1')
    included = (mask[..., None] & [1, 2, 4, 8]) != 0
    use = included.reshape(96, 12) & (included.sum(-1) >= 2).all(-1)[:, None]
    direction = unpack(axis, (96, 2), '<f8')
    prior = unpack(fits, (96, 4, 6), '<f8')
    xy, = bearings.execute('SELECT bearings FROM exposures WHERE id=? AND clock=?', key).fetchone()
    measured = unpack(xy, (96, 12, 2), '<f8')
    pos, = radio.execute('SELECT reported FROM packets WHERE passage=? AND scenario=?',
                         (passage, CLOCKS[name][0])).fetchone()
    reported = unpack(pos, (96, 12, 4), '<f8')[..., :2]
    true = unit((reported-noise(passage).noise[..., :2])-eye)
    cells = {}
    for stage, b, j in [('measured', measured, 0), ('epoch', true, 2)]:
        data = compare(b, reported-eye, use, direction)
        np.testing.assert_allclose(data[:, 0, :2], prior[:, j, :2], atol=1e-7, rtol=1e-10)
        np.testing.assert_array_equal(data[:, 0, :2], data[:, 1, :2])
        db.execute('INSERT INTO controls VALUES (?,?,?,?,?)', (*key, stage, m, pack(data, '<f8')))
        cells[stage] = data
    return mask, cells


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.limits) as parent, read(a.bearings) as bearings, read(a.source) as source,
          read(a.clock) as radio):
        prior = inherit(db, parent, 'projection_vector_limits_v1',
                        dict(methods=RULES, fields=FIELDS, shape=[96, 3, 8], dtype='<f8',
                             rho=RHO, sigma_m=SIGMA, threshold=LIMIT, numpy=np.__version__),
                        ('source', 'clock', 'projection_vector_limits', 'report_projection', 'turn_study'))
        own = meta(db)['hashes']
        if (prior['parent']['hashes']['bearings'] != own['bearings']
                or meta(radio)['hashes']['pixel_clock'] != own['pixel_clock']):
            raise ValueError('different bearing or simulated noise model')
        for g, error in radio.execute('SELECT id,noise FROM passages'):
            np.testing.assert_array_equal(unpack(error, (96, 12, 4), '<f8'), noise(g).noise)
        for profile in ('guarded', 'bundled'):
            views = source.execute("""SELECT id,passage,config,profile,signature,seed,camera FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', [v[:6] for v in views])
            for name in CLOCKS:
                records = []
                for i, g, *_, camera in views:
                    stop()
                    eye = np.array(json.loads(camera)['cameras']['cam0']['enu'][:2])
                    records.append(visit(db, parent, bearings, radio, i, g, eye, name))
                masks = np.stack([r[0] for r in records])
                for stage in ('measured', 'epoch'):
                    data = np.stack([r[1][stage] for r in records])
                    rows.extend(summarize(profile, name, stage, masks, data, groups, seeds))
                db.commit()
        if len(rows) != 48 or db.execute('SELECT count(*) FROM controls').fetchone()[0] != 880:
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_vector_covariance_v1', ('limits', 'bearings', 'source', 'clock'),
            ('projection_vector_covariance', 'projection_vector_covariance_study', 'pixel_clock',
             'projection_vector_limits', 'projection_vector', 'report_projection', 'turn_study'), run)
