"""Cross the training and evaluation correlations on existing measured camera windows."""
import json

import numpy as np

from .distinct_study import read
from .projection_correlation_transfer import ARMS, LEVELS, MISSING, PERCENTILE, calibrate, summarize
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE folds(profile TEXT,seed TEXT,model INTEGER,cut REAL,contributors TEXT,support INTEGER,warnings INTEGER,
 PRIMARY KEY(profile,seed,model)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER PRIMARY KEY REFERENCES views,calls BLOB);
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.correlation) as src, read(a.previous) as old:
        prior = inherit(db, src, 'projection_correlation_v1',
                        dict(arms=ARMS, rho=LEVELS, clock='shared', q=PERCENTILE, method='higher',
                             shape=[3, 3, 5, 96, 3], missing=MISSING, dtype='u1', numpy=np.__version__),
                        ('projection_correlation', 'projection_terms', 'projection_anchors', 'turn_study'))
        prev = meta(old)
        if (prev['study'] != 'projection_axis_cutoff_v1' or prev['settings']['rules'][0] != 'norm'
                or prev['hashes']['source'] != prior['hashes']['anchors']
                or prior['settings']['rho'] != list(LEVELS) or prev['settings']['arms'] != prior['settings']['arms']
                or prior['settings']['arms'] != list(map(list, ARMS))):
            raise ValueError('mismatched controls or conditions')
        for profile in ('guarded', 'bundled'):
            views = src.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            cells = []
            for i, *_ in views:
                stop()
                b, r = src.execute("SELECT masks,residuals FROM checks WHERE id=? AND clock='shared'",
                                   (i,)).fetchone()
                shape = len(LEVELS), len(ARMS), 96, 3
                cells.append((unpack(b, shape, 'u1'), unpack(r, (*shape, 2), '<f8')))
            masks, x = (np.stack(items, axis=2) for items in zip(*cells, strict=True))
            cuts, records, calls = calibrate(masks, x, seeds)
            for held, other, cut, n, counts in records:
                members = sorted(views[k][0] for k in other)
                val, ids, count, hits = old.execute("""SELECT cut,contributors,support,warnings FROM folds
                    WHERE profile=? AND seed=? AND percentile=? AND rule='norm'""",
                    (profile, str(held), PERCENTILE)).fetchone()
                if (val != cut[0] or members != sorted(json.loads(ids)) or count != n or hits != counts[0]):
                    raise ValueError('inconsistent reference calibration')
                for t in range(len(LEVELS)):
                    db.execute('INSERT INTO folds VALUES (?,?,?,?,?,?,?)',
                               (profile, str(held), t, float(cut[t]), json.dumps(members), n, int(counts[t])))
            for k, (i, *_) in enumerate(views):
                stop()
                b, r = old.execute("SELECT mask,calls FROM decisions WHERE id=? AND clock='shared' AND percentile=?",
                                   (i, PERCENTILE)).fetchone()
                np.testing.assert_array_equal(masks[0, :, k], unpack(b, (5, 96, 3), 'u1'))
                np.testing.assert_array_equal(calls[0, 0, :, k], unpack(r, (3, 5, 96, 3), 'u1')[0])
                db.execute('INSERT INTO decisions VALUES (?,?)', (i, pack(calls[:, :, :, k], 'u1')))
            rows.extend(summarize(profile, calls, cuts, groups, seeds))
            db.commit()
        if (len(rows) != 90 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 110
                or db.execute('SELECT count(*) FROM folds').fetchone()[0] != 30):
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_correlation_transfer_v1', ('correlation', 'previous'),
            ('projection_correlation_transfer', 'projection_correlation_transfer_study',
             'projection_correlation', 'projection_terms', 'projection_anchors', 'turn_study'), run)
