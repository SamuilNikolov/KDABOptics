"""Calibrate separate score thresholds using other aircraft's unshifted measurements."""
import json

import numpy as np

from .distinct_study import read
from .projection_axis_cutoff import ARMS, BITS, QUANTILES, RULES, fit, scores, summary
from .report_projection import CLOCKS
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE folds(profile TEXT,seed TEXT,percentile INTEGER,rule TEXT,cut REAL,
 contributors TEXT,support INTEGER,warnings INTEGER,
 PRIMARY KEY(profile,seed,percentile,rule)) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER REFERENCES views,clock TEXT,percentile INTEGER,mask BLOB,calls BLOB,
 PRIMARY KEY(id,clock,percentile)) WITHOUT ROWID;
"""
SOURCES = ('source', 'projection_axes', 'projection_axes_study', 'projection_terms', 'projection_anchors',
           'report_projection', 'pixel_clock', 'turn_study')


def panel(anchors, axes, views, name, stop):
    mask = np.empty((len(ARMS), len(views), 288), 'u1')
    delta = np.empty((*mask.shape, 2))
    for k, (i, *_) in enumerate(views):
        stop()
        for j, arm in enumerate(ARMS):
            b, x = anchors.execute("""SELECT mask,measured FROM decisions
                WHERE id=? AND clock=? AND axis=? AND shift=?""", (i, name, *arm)).fetchone()
            mask[j, k] = unpack(b, (288,), 'u1')
            delta[j, k] = unpack(x, (288, 2), '<f8')
        b, = axes.execute('SELECT masks FROM warnings WHERE id=? AND clock=?', (i, name)).fetchone()
        np.testing.assert_array_equal(mask[:, k], unpack(b, mask[:, k].shape, 'u1'))
    return scores(delta, mask), mask


def train(db, prior, profile, views, controls, seeds):
    fitted = {}
    for q in QUANTILES:
        cuts, records = fit(controls, seeds, q)
        for r in records:
            seed = str(r['seed'])
            members = sorted(views[k][0] for k in r['index'])
            if q == 99:
                cut, other, support = prior.execute('SELECT cut,contributors,support FROM folds '
                    'WHERE profile=? AND seed=?', (profile, seed)).fetchone()
                if cut != r['cut'][0] or sorted(json.loads(other)) != members or r['support'] != support:
                    raise ValueError('prior threshold mismatch')
            for j, rule in enumerate(RULES):
                db.execute('INSERT INTO folds VALUES (?,?,?,?,?,?,?,?)',
                           (profile, seed, q, rule, float(r['cut'][j]), json.dumps(members),
                            int(r['support']), int(r['warnings'][j])))
        fitted[q] = cuts, records
    return fitted


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.axes) as axes, read(a.source) as anchors, read(a.thresholds) as prior:
        parent = inherit(db, axes, 'projection_axes_v1',
                         dict(arms=ARMS, clocks=CLOCKS, rules=RULES, percentiles=QUANTILES, train='shared',
                              interpolation='higher', missing=255, shape=[len(RULES), len(ARMS), 96, 3],
                              dtype='u1', numpy=np.__version__), SOURCES)
        old = meta(prior)
        if (parent['settings']['arms'] != [list(k) for k in ARMS] or tuple(parent['settings']['bits']) != RULES
                or old['study'] != 'projection_thresholds_v1' or old['settings']['quantile'] != .99
                or old['hashes']['source'] != meta(anchors)['hashes']['source']):
            raise ValueError('incompatible original panel')
        for profile in ('guarded', 'bundled'):
            views = axes.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            shared = panel(anchors, axes, views, 'shared', stop)
            fitted = train(db, prior, profile, views, shared[0][:, 0], seeds)
            for name in CLOCKS:
                values, mask = shared if name == 'shared' else panel(anchors, axes, views, name, stop)
                for q, (cuts, records) in fitted.items():
                    stop()
                    calls = np.where(BITS[mask] >= 2, values >= cuts[:, None, :, None], 255)
                    for k, (i, *_) in enumerate(views):
                        if q == 99:
                            for j, arm in enumerate(ARMS):
                                b, = prior.execute("""SELECT alerts FROM decisions WHERE id=? AND clock=?
                                    AND axis=? AND shift=? AND rule='train99'""", (i, name, *arm)).fetchone()
                                np.testing.assert_array_equal(calls[0, j, k] == 1, unpack(b, (288,), 'u1'))
                        db.execute('INSERT INTO decisions VALUES (?,?,?,?,?)',
                                   (i, name, q, pack(mask[:, k], 'u1'), pack(calls[:, :, k], 'u1')))
                    rows.extend(summary(profile, name, q, values, mask, cuts, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if (len(rows) != 240 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 880
                or db.execute('SELECT count(*) FROM folds').fetchone()[0] != 60):
            raise ValueError('incomplete cutoff analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_axis_cutoff_v1', ('source', 'axes', 'thresholds'),
            ('projection_axis_cutoff', 'projection_axis_cutoff_study', *SOURCES[1:]), run)
