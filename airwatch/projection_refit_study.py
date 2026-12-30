"""Cross two training selections with two optical test selections on frozen image scores."""
import json

import numpy as np

from .distinct_study import read
from .projection_refit import OUTCOMES, calibrate, classify, compare, omissions
from .projection_thresholds_study import PROFILES, panel
from .report_projection import CASES, CLOCKS
from .trial_archive import execute, inherit, meta
from .turn_study import pack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,seed TEXT,passage INTEGER,keep INTEGER);
CREATE TABLE folds(profile TEXT,train TEXT,held TEXT,contributors TEXT,seeds INTEGER,support INTEGER,cut REAL,
 PRIMARY KEY(profile,train,held)) WITHOUT ROWID;
CREATE TABLE influence(profile TEXT,train TEXT,held TEXT,omitted INTEGER REFERENCES views,
 seeds INTEGER,support INTEGER,cut REAL,PRIMARY KEY(profile,train,held,omitted),
 FOREIGN KEY(profile,train,held) REFERENCES folds) WITHOUT ROWID;
CREATE TABLE decisions(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,train TEXT,test TEXT,
 state BLOB,PRIMARY KEY(id,clock,axis,shift,train,test)) WITHOUT ROWID;
"""


def fit_all(db, thresholds, profile, ids, seeds, controls, choices):
    results = {}
    for method, allowed in choices.items():
        cuts = np.full(len(seeds), np.nan)
        levels, moves = [], []
        attempts = 0
        for held in sorted(set(seeds)):
            fit = calibrate(controls, seeds, held, allowed, require_four=method == 'motion')
            key = profile, method, str(held)
            members = [ids[j] for j in fit.indices]
            if method == 'original':
                q, source, n = thresholds.execute('SELECT cut,contributors,support FROM folds WHERE profile=? AND seed=?',
                                                 (profile, str(held))).fetchone()
                expected = [ids[j] for j in np.flatnonzero(seeds != held)]
                if fit.cut != q or fit.n_scores != n or expected != json.loads(source):
                    raise ValueError('different baseline calibration')
            db.execute('INSERT INTO folds VALUES (?,?,?,?,?,?,?)',
                       (*key, json.dumps(members), fit.n_seeds, fit.n_scores, fit.cut))
            if fit.cut is not None:
                levels.append(fit.cut)
                cuts[seeds == held] = fit.cut
            for j, reduced in omissions(controls, seeds, held, allowed, fit):
                attempts += 1
                db.execute('INSERT INTO influence VALUES (?,?,?,?,?,?,?)',
                           (*key, ids[j], reduced.n_seeds, reduced.n_scores, reduced.cut))
                if fit.cut is not None and reduced.cut is not None:
                    moves.append(abs(fit.cut-reduced.cut))
        stats = dict(fits=len(levels), cut_low=min(levels, default=None), cut_high=max(levels, default=None),
                     cut_median=float(np.median(levels)) if levels else None, omissions=attempts,
                     valid_omissions=len(moves), max_move=max(moves, default=None),
                     median_move=float(np.median(moves)) if moves else None)
        results[method] = cuts, stats
    return results


def decision_rows(db, profile, clock, bundle, fits, choices):
    ids, _, _, passages, _, cases = bundle
    zero, original_mask = cases['control', 0]
    for test, kept in choices.items():
        baseline = {name: classify(zero, cut, kept) for name, (cut, _) in fits.items()}
        for axis, m in CASES:
            scores, mask = cases[axis, m]
            prior = classify(scores, fits['original'][0], kept)
            for train, (cut, stats) in fits.items():
                state = classify(scores, cut, kept)
                db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',
                    ((i, clock, axis, m, train, test, pack(s, 'u1')) for i, s in zip(ids, state, strict=True)))
                summary = compare(state, baseline[train], mask, original_mask, prior, passages)
                yield dict(profile=profile, clock=clock, train=train, test=test, axis=axis, shift_m=m,
                           **summary, **stats)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.thresholds) as gates, read(a.motion) as motion:
        inherit(db, motion, 'projection_motion_v1',
                dict(numpy=np.__version__, codes=OUTCOMES, quantile=.99, interpolation='higher',
                     require_other_seeds=4, clock='shared'),
                ('source', 'thresholds', 'projection_motion', 'projection_motion_study', 'report_projection',
                 'report_projection_study', 'turn_study', 'projection_thresholds', 'projection_thresholds_study'))
        if meta(src)['study'] != 'report_projection_v1' or meta(gates)['study'] != 'projection_thresholds_v1':
            raise ValueError('unexpected projection or threshold archive')
        for profile in PROFILES:
            stop()
            shared = panel(src, profile, 'shared')
            ids, signatures, seeds, passages, _, cases = shared
            motion_rows = {i: (seed, passage, status == 'kept') for i, seed, passage, status in motion.execute(
                'SELECT id,seed,passage,status FROM views WHERE profile=?', (profile,))}
            if (set(ids) != set(motion_rows)
                    or any(motion_rows[i][:2] != (seeds[j], passages[j]) for j, i in enumerate(ids))):
                raise ValueError('motion grid changed')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', ((i, profile, *motion_rows[i]) for i in ids))
            choices = dict(original=np.ones(len(ids), bool), motion=np.array([motion_rows[i][2] for i in ids]))
            fits = fit_all(db, gates, profile, ids, seeds, cases['control', 0][0], choices)
            for clock in CLOCKS:
                stop()
                data = shared if clock == 'shared' else panel(src, profile, clock)
                if data[:2] != (ids, signatures):
                    raise ValueError('changed order')
                rows.extend(decision_rows(db, profile, clock, data, fits, choices))
                db.commit()
    if (len(rows) != 1056 or db.execute('SELECT count(*) FROM decisions').fetchone()[0] != 58080
            or db.execute('SELECT count(*) FROM folds').fetchone()[0] != 20):
        raise ValueError('incomplete factorial comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_refit_v1', ('source', 'thresholds', 'motion'),
            ('projection_refit', 'projection_refit_study', 'projection_motion', 'projection_motion_study',
             'report_projection', 'report_projection_study', 'projection_thresholds',
             'projection_thresholds_study', 'turn_study'), run)
