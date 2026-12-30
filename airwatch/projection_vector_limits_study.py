"""Compare measured, exposure and exact-epoch bearings on a fixed sample of reports."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_bearing import horizontal
from .projection_vector_limits import FIELDS, STAGES, replay, summarize
from .report_projection import CLOCKS
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE controls(id INTEGER REFERENCES views,clock TEXT,mask BLOB,axis BLOB,fits BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, parent, anchors, radio, lens, i, passage, name):
    key = i, name
    m, old = parent.execute("""SELECT mask,data FROM estimates WHERE id=? AND clock=?
        AND axis='control' AND shift=0""", key).fetchone()
    mask = unpack(m, (96, 3), 'u1')
    previous = unpack(old, (96, 4, 7), '<f8')[:, -1, :4]
    points = anchors.execute('SELECT measured,reference FROM exposures WHERE id=? AND clock=?',
                             key).fetchone()
    measured, exact = (horizontal(lens, unpack(z, (96, 12, 2), '<f8')) for z in points)
    row = radio.execute("""SELECT reported,noise FROM packets JOIN passages ON passage=id
        WHERE passage=? AND scenario=?""", (passage, CLOCKS[name][0])).fetchone()
    positions, noise = (unpack(z, (96, 12, 4), '<f8')[..., :2] for z in row)
    data, axis = replay(mask, measured, exact, positions-lens.eye[:2], (positions-noise)-lens.eye[:2])
    np.testing.assert_allclose(data[:, 0, :4], previous, atol=1e-8, rtol=1e-11)
    db.execute('INSERT INTO controls VALUES (?,?,?,?,?)', (*key, m, pack(axis, '<f8'), pack(data, '<f8')))
    return mask, data


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.vector) as parent, read(a.source) as source, read(a.anchors) as anchors,
          read(a.clock) as radio):
        prior = inherit(db, parent, 'projection_vector_v1',
                        dict(stages=STAGES, fields=FIELDS, shape=[96, 4, 6], dtype='<f8',
                             clocks=CLOCKS, numpy=np.__version__),
                        ('source', 'clock', 'projection_vector', 'projection_bearing', 'turn_study'))
        other, own = meta(anchors), meta(db)['hashes']
        if (other['study'] != 'projection_anchors_v1'
                or other['hashes']['source'] != own['source'] or other['hashes']['clock'] != own['clock']
                or other['parent'] != prior['parent']['parent']
                or other['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('different cameras, report histories or parent study')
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
                    lens = lens_from_record(json.loads(camera), 0, True)
                    records.append(visit(db, parent, anchors, radio, lens, i, g, name))
                masks, data = map(np.stack, zip(*records, strict=True))
                rows.extend(summarize(profile, name, masks, data, groups, seeds))
                db.commit()
        if len(rows) != 40 or db.execute('SELECT count(*) FROM controls').fetchone()[0] != 440:
            raise ValueError('incomplete diagnostic')


if __name__ == '__main__':
    execute(__doc__, 'projection_vector_limits_v1', ('vector', 'anchors', 'source', 'clock'),
            ('projection_vector_limits', 'projection_vector_limits_study', 'projection_vector',
             'projection_bearing', 'report_projection', 'turn_study'), run)
