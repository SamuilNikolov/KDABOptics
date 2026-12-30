"""Report-only 95 percent intervals at fixed measured, exposure and epoch bearings."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_bearing import horizontal
from .projection_display_uncertainty import FIELDS, METHODS, RHO, SIGMA, STAGES, Z, replay, summarize
from .report_projection import CLOCKS, CUT
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,sky TEXT,profile TEXT,signature TEXT);
CREATE TABLE controls(id INTEGER REFERENCES views,clock TEXT,mask BLOB,code BLOB,data BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, paired, anchors, radio, lens, i, passage, name):
    key = i, name
    m, c, x, y = paired.execute(
        "SELECT mask,measured_code,measured_m,reference_m FROM windows WHERE id=? AND clock=? "
        "AND axis='control' AND shift=0", key).fetchone()
    mask, code = [unpack(blob, (96, 3), 'u1') for blob in (m, c)]
    points = anchors.execute('SELECT measured,reference FROM exposures WHERE id=? AND clock=?', key).fetchone()
    measured, exposure = [horizontal(lens, unpack(z, (96, 12, 2), '<f8')) for z in points]
    row = radio.execute('SELECT reported,noise FROM packets JOIN passages ON passage=id '
                        'WHERE passage=? AND scenario=?', (passage, CLOCKS[name][0])).fetchone()
    positions, noise = [unpack(z, (96, 12, 4), '<f8')[..., :2] for z in row]
    data = replay(mask, measured, exposure, positions-lens.eye[:2], noise)
    for j, blob in enumerate((x, y)):
        np.testing.assert_allclose(data[..., j, 0], unpack(blob, mask.shape, '<f8'), rtol=0., atol=1e-10)
    db.execute('INSERT INTO controls VALUES (?,?,?,?,?)', (*key, m, c, pack(data, '<f8')))
    return code, data


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.paired) as paired, read(a.source) as source, read(a.anchors) as anchors, read(a.clock) as radio):
        prior = inherit(db, paired, 'projection_display_reference_v1',
                        dict(arms=METHODS, fields=FIELDS, stages=STAGES, rho=RHO, sigma=SIGMA, z=Z, cut=CUT,
                             shape=[96, 3, 3, 3], units='m', dtype='<f8', numpy=np.__version__),
                        ('source', 'clock', 'anchors', 'projection_display_reference',
                         'projection_display_reference_study', 'projection_bearing', 'turn_study'))
        if (prior['settings']['cut'] != CUT or prior['parent']['parent']['parent']['grid']['parent']
                ['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible camera or warning threshold')
        for profile in ('guarded', 'bundled'):
            views = source.execute('SELECT id,passage,config,sky,profile,signature,camera FROM views '
                                   'WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            if (len(views) != 55 or len(set(groups)) != 9 or [v[:-1] for v in views] != paired.execute(
                    'SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()):
                raise ValueError('inconsistent recording set')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', [v[:-1] for v in views])
            for name in CLOCKS:
                records = []
                for i, g, *_, camera in views:
                    stop()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    records.append(visit(db, paired, anchors, radio, lens, i, g, name))
                code, data = map(np.stack, zip(*records, strict=True))
                rows.extend(summarize(profile, name, groups, code, data, np.ones(55, bool), 'full'))
                if profile == 'guarded' and name == 'shared':
                    large = np.abs(data[..., 0, 0]) >= 25.
                    excluded = large.any((1, 2))
                    if excluded.sum() != 1 or large.sum() != 188:
                        raise ValueError('different large control sample')
                    rows.extend(summarize(profile, name, groups, code, data, ~excluded, 'without_recording'))
                db.commit()
        if len(rows) != 162 or db.execute('SELECT count(*) FROM controls').fetchone()[0] != 440:
            raise ValueError('incomplete controls')


if __name__ == '__main__':
    execute(__doc__, 'projection_display_uncertainty_v1', ('paired', 'anchors', 'source', 'clock'),
            ('projection_display_uncertainty', 'projection_display_uncertainty_study', 'projection_bearing',
             'projection_display_reference', 'projection_display_reference_study', 'projection_vector_limits',
             'projection_vector_covariance', 'report_projection', 'turn_study'), run)
