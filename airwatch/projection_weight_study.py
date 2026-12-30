"""Compare a predetermined vertical weight with calibrated norm and horizontal scores."""
import json

import numpy as np

from .distinct_study import read
from .projection_weight import (ARMS, CASES, HEIGHTS, LABELS, MISSING, TIMING, WEIGHT,
                                events, fit, score, summarize)
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE folds(profile TEXT,seed TEXT,rule TEXT,cut REAL,contributors TEXT,support INTEGER,warnings INTEGER,
 PRIMARY KEY(profile,seed,rule)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER REFERENCES views,clock TEXT,mask BLOB,calls BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
SOURCES = ('calib', 'projection_height', 'projection_height_study', 'projection_axis_cutoff',
           'projection_axes', 'projection_terms', 'projection_anchors', 'report_projection', 'turn_study')


def panel(src, views, name, stop):
    rows = []
    for i, *_ in views:
        stop()
        x, m, prior = src.execute('SELECT delta,mask,calls FROM results WHERE id=? AND clock=?',
                                   (i, name)).fetchone()
        shape = len(HEIGHTS), len(ARMS), 288
        h, arm = np.array(CASES).T
        rows.append((unpack(x, (*shape, 2), '<f8')[h, arm], unpack(m, shape, 'u1')[h, arm],
                     unpack(prior, (4, *shape), 'u1')[1:3, h, arm]))
    delta, mask, previous = zip(*rows, strict=True)
    mask = np.stack(mask, axis=1)
    return score(np.stack(delta, axis=1), mask), mask, np.stack(previous, axis=2)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.height) as src, read(a.calib) as calib:
        parent = inherit(db, src, 'projection_height_v1',
                         dict(arms=ARMS, clocks=TIMING, heights_m=HEIGHTS, cases=CASES, rules=LABELS,
                              weight=WEIGHT, percentile=95, missing=MISSING,
                              shape=[len(LABELS), len(CASES), 96, 3], numpy=np.__version__), SOURCES)
        old = parent['settings']
        if (tuple(old['heights_m']) != HEIGHTS or old['arms'] != [list(k) for k in ARMS]
                or old['percentile'] != 95 or old['rules'][1:3] != list(LABELS[:2])):
            raise ValueError('incompatible original panel')
        for profile in ('guarded', 'bundled'):
            views = src.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            original = panel(src, views, 'shared', stop)
            cuts, records = fit(original[0][:, 0], seeds, 95)
            for r in records:
                seed = str(r['seed'])
                members = sorted(views[k][0] for k in r['index'])
                for j, rule in enumerate(LABELS):
                    cut = float(r['cut'][j])
                    if j < 2:
                        old_cut, other = calib.execute('SELECT cut,contributors FROM folds WHERE percentile=95 '
                                  'AND profile=? AND seed=? AND rule=?', (profile, seed, rule)).fetchone()
                        if cut != old_cut or sorted(json.loads(other)) != members:
                            raise ValueError('changed calibration')
                    db.execute('INSERT INTO folds VALUES (?,?,?,?,?,?,?)',
                               (profile, seed, rule, cut, json.dumps(members),
                                int(r['support']), int(r['warnings'][j])))
            for name in TIMING:
                values, mask, prior = original if name == 'shared' else panel(src, views, name, stop)
                calls = events(values, cuts, mask)
                np.testing.assert_array_equal(calls[:2], prior)
                for k, (i, *_) in enumerate(views):
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?)',
                               (i, name, pack(mask[:, k], 'u1'), pack(calls[:, :, k], 'u1')))
                rows.extend(summarize(profile, name, cuts, records, calls, mask, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if (len(rows) != 84 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 220
                or db.execute('SELECT count(*) FROM folds').fetchone()[0] != 30):
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_weight_v1', ('height', 'calib'),
            ('projection_weight', 'projection_weight_study', *SOURCES[1:]), run)
