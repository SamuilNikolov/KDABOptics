"""Learn landmark candidate rankings on a separate recording and audit every choice."""
import json
from time import perf_counter_ns

import cv2
import numpy as np

from .distinct_study import read
from .exit_centers import refine, scale_errors
from .peak_capture import stream
from .peak_track import follow
from .rear_match import Proposal
from .rear_rank import METHODS, PENALTY, choose, learn
from .rear_symmetry import select
from .trial_archive import execute, inherit

DDL = """
CREATE TABLE outputs(source TEXT,frame INTEGER,rank INTEGER,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 cost_ms REAL,PRIMARY KEY(source,frame,rank)) WITHOUT ROWID;
CREATE TABLE scores(source TEXT,frame INTEGER,rank INTEGER,spacing_pct REAL,worst_pct REAL,
 PRIMARY KEY(source,frame,rank),FOREIGN KEY(source,frame,rank) REFERENCES outputs) WITHOUT ROWID;
CREATE TABLE models(source TEXT,method TEXT,trained_on TEXT,frames TEXT,coefficients TEXT,
 PRIMARY KEY(source,method),CHECK(source!=trained_on)) WITHOUT ROWID;
CREATE TABLE decisions(source TEXT,frame INTEGER,method TEXT,rank INTEGER,confirmed INTEGER,
 cost_us REAL,PRIMARY KEY(source,frame,method),
 FOREIGN KEY(source,frame,rank) REFERENCES outputs) WITHOUT ROWID;
"""


def collect(a, db, peaks, cues, name, stop):
    frames = {}
    for i, t, gray in stream(getattr(a, name), name, stop):
        values = np.array(list(peaks.execute("""SELECT x1,y1,x2,y2,score,spacing FROM candidates
                            WHERE source=? AND frame=? ORDER BY rank""", (name, i))))
        appearance = list(cues.execute("""SELECT mirror,texture,cores FROM cues
                          WHERE source=? AND frame=? ORDER BY rank""", (name, i)))
        if len(values) != 12 or len(appearance) != 12:
            raise ValueError('incomplete proposals')
        x = np.column_stack((values[:, 4], appearance, np.log(values[:, 5])))
        frames[i] = t, x, [Proposal(*r) for r in values]
        for j, p in enumerate(values, 1):
            tic = perf_counter_ns()
            xy = refine(gray, p[:4].tolist(), 'ring')[0]
            cost = (perf_counter_ns()-tic)*1.e-6
            db.execute('INSERT INTO outputs VALUES (?,?,?,?,?,?,?,?)', (name, i, j, *xy, cost))
    return frames


def review(db, reference, name, frames):
    examples = []
    for frame, *xy in reference.execute("""SELECT frame,x1,y1,x2,y2 FROM frames
                      WHERE source=? AND review='both' ORDER BY frame""", (name,)):
        y = []
        for rank, *pt in db.execute("""SELECT rank,x1,y1,x2,y2 FROM outputs
                          WHERE source=? AND frame=? ORDER BY rank""", (name, frame)):
            _, _, spacing, _, _, worst = scale_errors(pt, xy)
            db.execute('INSERT INTO scores VALUES (?,?,?,?,?)', (name, frame, rank, spacing, worst))
            y.append(worst <= 10.)
        examples.append((name, frame, frames[frame][1], np.array(y)))
    if len(examples) != 19:
        raise ValueError('incomplete review')
    return examples


def predict(db, test, frames, models):
    for k in ('original', 'cores', *METHODS):
        choices = []
        for i, (t, x, candidates) in frames.items():
            tic = perf_counter_ns()
            rank = choose(x, models[k]) if k in models else select(x[:, 0], x[:, 1:4], k)
            choices.append((i, rank, (perf_counter_ns()-tic)/1.e3, (t, [candidates[rank-1]])))
        confirmation = follow((r[3] for r in choices), 'winner_confirm')
        for (i, rank, cost, _), (hit, _, _) in zip(choices, confirmation, strict=True):
            db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)', (test, i, k, rank, int(hit is not None), cost))


def summary(db, name):
    possible = db.execute('SELECT count(distinct frame) FROM scores WHERE source=? AND worst_pct<=10.',
                          (name,)).fetchone()[0]
    for confirm in (0, 1):
        for k in ('original', 'cores', *METHODS):
            scored = {i: (w, abs(s)) for i, w, s in db.execute("""SELECT frame,worst_pct,spacing_pct
                       FROM decisions JOIN scores USING(source,frame,rank)
                       WHERE source=? AND method=? AND confirmed>=?""", (name, k, confirm))}
            correct = {i for i, (w, _) in scored.items() if w <= 10.}
            if k == 'original':
                base = correct
                support = set(scored)
            overlap = support & set(scored)
            times = np.array(list(db.execute("""SELECT cost_us,cost_ms FROM decisions
                             JOIN outputs USING(source,frame,rank) WHERE source=? AND method=?""", (name, k))))
            yield dict(test=name, selection='confirmed' if confirm else 'current', method=k,
                       processed=len(times), reviewed=19, possible=possible, issued=len(scored),
                       correct=len(correct), wrong=len(scored)-len(correct), withheld=19-len(scored),
                       strict=sum(w <= 5. for w, _ in scored.values()), matched=len(overlap),
                       fixed=len((correct-base) & overlap), damaged=len((base-correct) & overlap),
                       new_correct=len(correct-overlap), lost_correct=len(base-overlap),
                       spacing_mae_pct=round(float(np.mean([s for _, s in scored.values()])), 5) if scored else None,
                       rank_p95_us=round(float(np.quantile(times[:, 0], .95)), 3),
                       refine_one_p95_ms=round(float(np.quantile(times[:, 1], .95)), 4))


def run(a, db, stop, rows):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    settings = dict(methods=METHODS, penalty=PENALTY, threads=1, opencv=cv2.__version__,
                    numpy=np.__version__, tolerance_pct=10.)
    with read(a.cues) as cues, read(a.peaks) as peaks:
        parent = inherit(db, cues, 'rear_symmetry_v1', settings, ('source', 'peaks', 'bhx', 'bbu',
                      'rear_symmetry', 'rear_match', 'rear_peaks', 'peak_track', 'peak_capture',
                      'rear_review', 'exit_centers'))
        if parent['settings']['opencv'] != cv2.__version__:
            raise ValueError('changed decoder')
        data = {name: collect(a, db, peaks, cues, name, stop) for name in ('bhx', 'bbu')}
        db.commit()
        print('All candidates refined', flush=True)
        with read(a.source) as ref:
            samples = {name: review(db, ref, name, data[name]) for name in data}
        for test, train in [('bhx', 'bbu'), ('bbu', 'bhx')]:
            stop()
            models = {}
            for method in METHODS:
                coef, frames = learn(samples[train], train, test, method)
                db.execute('INSERT INTO models VALUES (?,?,?,?,?)',
                           (test, method, train, json.dumps(frames), json.dumps(coef.tolist())))
                models[method] = coef
            predict(db, test, data[test], models)
            rows.extend(summary(db, test))
        for k in ('original', 'cores'):
            query = """SELECT source,frame,rank,confirmed FROM decisions
                       WHERE method=? ORDER BY source,frame"""
            if list(db.execute(query, (k,))) != list(cues.execute(query, (k,))):
                raise ValueError('changed original or contrast results')
    for table, n in [('outputs', 9948), ('scores', 456), ('models', 6), ('decisions', 4145)]:
        if db.execute('SELECT count(*) FROM '+table).fetchone() != (n,):
            raise ValueError('incomplete '+table)


if __name__ == '__main__':
    execute(__doc__, 'rear_rank_v1', ('source', 'peaks', 'cues', 'bhx', 'bbu'),
            ('rear_rank', 'rear_rank_study', 'rear_symmetry', 'rear_match', 'rear_peaks',
             'peak_track', 'peak_capture', 'rear_review', 'exit_centers', 'pass_checks'), run)
