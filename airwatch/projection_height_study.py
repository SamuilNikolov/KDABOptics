"""Replay simulated vertical displacements against frozen camera observations."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_height import ARMS, CUT, HEIGHTS, MISSING, NAMES, RULES, TIMING, decide, raise_reports, summarize
from .report_projection import CASES, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,delta BLOB,mask BLOB,outside BLOB,calls BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
SOURCES = ('source', 'projection_axis_cutoff', 'projection_axis_cutoff_study', 'projection_axes',
           'projection_terms', 'projection_anchors', 'report_projection', 'pixel_clock', 'turn_study')


def replay(anchors, calib, radio, lens, i, passage, name, cuts):
    r, x = anchors.execute('SELECT reason,measured FROM exposures WHERE id=? AND clock=?',
                           (i, name)).fetchone()
    reason = unpack(r, (96, 12), 'u1')
    points = unpack(x, (96, 12, 2), '<f8')
    _, kept, reports = packets(radio, passage, name)
    np.testing.assert_array_equal(kept, reason != 1)
    expanded = raise_reports(reports[[CASES.index(arm) for arm in ARMS]])
    d, b, _, inside = evaluate(lens, expanded, points, reason)
    shape = (len(HEIGHTS), len(ARMS), 288)
    mask = b.reshape(shape)
    delta = d.reshape(*shape, 2)
    outside = np.packbits((~inside).reshape(*shape, 4), axis=-1, bitorder='little')[..., 0]
    calls = decide(delta, mask, cuts)
    for k, arm in enumerate(ARMS):
        old, = anchors.execute('SELECT measured FROM decisions WHERE id=? AND clock=? AND axis=? AND shift=?',
                                (i, name, *arm)).fetchone()
        v = unpack(old, (288, 2), '<f8')
        np.testing.assert_allclose(delta[0, k], v, rtol=0., atol=1e-10)
        np.testing.assert_array_equal(calls[0, 0, k] == 1, np.linalg.norm(v, axis=-1) >= CUT)
    b, prior = calib.execute('SELECT mask,calls FROM decisions WHERE id=? AND clock=? AND percentile=95',
                             (i, name)).fetchone()
    np.testing.assert_array_equal(mask[0], unpack(b, shape[1:], 'u1'))
    np.testing.assert_array_equal(calls[1:, 0], unpack(prior, (3, *shape[1:]), 'u1'))
    return delta, mask, outside, calls


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as anchors, read(a.calib) as calib, read(a.clock) as radio, read(a.original) as orig):
        parent = inherit(db, calib, 'projection_axis_cutoff_v1',
                         dict(arms=ARMS, clocks=TIMING, heights_m=HEIGHTS, rules=NAMES, fixed=CUT,
                              percentile=95, missing=MISSING, shape=[len(HEIGHTS), len(ARMS), 96, 3],
                              units='1000 pixels / focal length', numpy=np.__version__), SOURCES)
        prior = meta(anchors)
        files = meta(db)['hashes']
        if (tuple(parent['settings']['rules']) != RULES or prior['study'] != 'projection_anchors_v1'
                or prior['hashes']['source'] != files['original'] or prior['hashes']['clock'] != files['clock']
                or prior['hashes']['report_projection_study'] != files['report_projection_study']
                or prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('changed original inputs or calibration')
        for profile in ('guarded', 'bundled'):
            views = calib.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in TIMING:
                records = []
                for i, passage, _, _, _, seed in views:
                    stop()
                    camera, = orig.execute('SELECT camera FROM views WHERE id=?', (i,)).fetchone()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    lookup = dict(calib.execute('SELECT rule,cut FROM folds WHERE percentile=95 '
                                  'AND profile=? AND seed=?', (profile, seed)))
                    cuts = np.array([lookup[k] for k in RULES])
                    d, m, o, c = replay(anchors, calib, radio, lens, i, passage, name, cuts)
                    db.execute('INSERT INTO results VALUES (?,?,?,?,?,?)',
                               (i, name, pack(d, '<f8'), pack(m, 'u1'), pack(o, 'u1'), pack(c, 'u1')))
                    records.append((m, c))
                rows.extend(summarize(profile, name, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 400 or db.execute('SELECT count(*) FROM results').fetchone()[0] != 220:
            raise ValueError('incomplete height study')


if __name__ == '__main__':
    execute(__doc__, 'projection_height_v1', ('source', 'calib', 'clock', 'original'),
            ('projection_height', 'projection_height_study', 'report_projection_study', *SOURCES[1:]), run)
