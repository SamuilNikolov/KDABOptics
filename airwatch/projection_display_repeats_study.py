"""Reuse original and repeated image warnings to check report-error selection."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_display_repeats import FIELDS, SHAPE, evaluate, summarize
from .projection_display_uncertainty import RHO, SIGMA, Z
from .projection_repeats import ARMS, NAMES, REPEATS, schedules
from .projection_repeats_study import generate
from .report_projection import CUT
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE controls(id INTEGER REFERENCES views,clock TEXT,data BLOB,counts BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, parent, check, row, name, reports, noise):
    i, *_, camera = row
    key = i, name
    lens = lens_from_record(json.loads(camera), 0, True)
    raw = parent.execute('SELECT mask,code FROM outcomes WHERE id=? AND clock=?', key).fetchone()
    mask, code = [unpack(x, (len(ARMS), *SHAPE), 'u1')[0] for x in raw]
    data, counts = evaluate(mask, code, reports[0, ..., :2]-lens.eye[:2], noise[..., :2])
    m, c, val = check.execute('SELECT mask,code,data FROM controls WHERE id=? AND clock=?', key).fetchone()
    for x, blob in [(mask, m), (code, c)]:
        np.testing.assert_array_equal(x[0], unpack(blob, SHAPE[1:], 'u1'))
    exact = unpack(val, (*SHAPE[1:], 3, 3), '<f8')[..., 2, :2]
    np.testing.assert_allclose(data[0], abs(exact), atol=1e-9, rtol=0.)
    db.execute('INSERT INTO controls VALUES (?,?,?,?)', (*key, pack(data, '<f8'), pack(counts, '<i2')))
    return counts


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.repeats) as parent, read(a.check) as check, read(a.projection) as original,
          read(a.source) as radio, read(a.vectors) as vectors):
        prev = inherit(db, parent, 'projection_repeats_v1',
                       dict(shape=[*SHAPE, 2], fields=FIELDS, rho=RHO, sigma=SIGMA, z=Z, cut=CUT,
                            repeats=REPEATS, clocks=NAMES, numpy=np.__version__, dtype='<f8'),
                       ('projection', 'source', 'vectors', 'pixel_clock', 'projection_repeats',
                        'projection_repeats_study', 'report_projection', 'turn_study'))
        comp = meta(check)
        own = meta(db)['hashes']
        if (comp['study'] != 'projection_display_uncertainty_v1' or prev['settings']['cut'] != CUT
                or ARMS[0] != ('control', 0) or NAMES != ('shared', 'late100') or SHAPE != (65, 96, 3)
                or comp['hashes']['source'] != own['projection'] or comp['hashes']['clock'] != own['source']
                or any(own[k] != comp['hashes'][k] for k in ('projection_display_uncertainty',
                        'projection_vector_covariance', 'projection_vector_limits', 'turn_study'))
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible inputs')
        records = {name: [] for name in NAMES}
        groups = []
        for passage in range(1, 10):
            stop()
            views = original.execute("""SELECT id,passage,config,seed,sky,camera FROM views
                                     WHERE passage=? AND profile='guarded' ORDER BY id""", (passage,)).fetchall()
            seeds, signals = schedules(passage)
            if ([(j, s) for j, s in enumerate(seeds)] != parent.execute(
                    'SELECT replicate,seed FROM seeds WHERE passage=? ORDER BY replicate', (passage,)).fetchall()
                    or [v[:5] for v in views] != parent.execute(
                    'SELECT * FROM views WHERE passage=? ORDER BY id', (passage,)).fetchall()):
                raise ValueError('inconsistent schedules')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', (v[:5] for v in views))
            groups.extend([passage]*len(views))
            for name in NAMES:
                reports, _ = generate(radio, vectors, passage, {x[2] for x in views}, signals, name)
                for row in views:
                    stop()
                    records[name].append(visit(db, parent, check, row, name, reports, signals.noise))
                db.commit()
            print('Checked passage', passage, flush=True)
        rows.extend(summarize(np.array([records[name] for name in NAMES]), np.array(groups)))


if __name__ == '__main__':
    execute(__doc__, 'projection_display_repeats_v1', ('repeats', 'check', 'projection', 'source', 'vectors'),
            ('projection_display_repeats', 'projection_display_repeats_study', 'projection_display_uncertainty',
             'projection_vector_covariance', 'projection_vector_limits', 'projection_repeats',
             'projection_repeats_study', 'report_projection', 'pixel_clock', 'turn_study'), run)
