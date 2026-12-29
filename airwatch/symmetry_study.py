"""Replay geometric appearance ranking before refining two real rear-view sequences."""
from time import perf_counter_ns

import cv2
import numpy as np

from .distinct_study import read
from .exit_centers import refine, scale_errors
from .peak_capture import stream
from .peak_track import follow
from .rear_match import Proposal
from .rear_symmetry import RULES, features, select
from .trial_archive import execute, inherit, meta

DDL = """
CREATE TABLE frames(source TEXT,frame INTEGER,t_s REAL,cost_ms REAL,PRIMARY KEY(source,frame)) WITHOUT ROWID;
CREATE TABLE cues(source TEXT,frame INTEGER,rank INTEGER,mirror REAL,texture REAL,cores REAL,
 PRIMARY KEY(source,frame,rank),FOREIGN KEY(source,frame) REFERENCES frames) WITHOUT ROWID;
CREATE TABLE decisions(source TEXT,frame INTEGER,method TEXT,rank INTEGER,confirmed INTEGER,
 x1 REAL,y1 REAL,x2 REAL,y2 REAL,PRIMARY KEY(source,frame,method),
 FOREIGN KEY(source,frame,rank) REFERENCES cues) WITHOUT ROWID;
CREATE TABLE scores(source TEXT,frame INTEGER,method TEXT,spacing_pct REAL,inverse_pct REAL,
 center_pct REAL,worst_pct REAL,PRIMARY KEY(source,frame,method),
 FOREIGN KEY(source,frame,method) REFERENCES decisions) WITHOUT ROWID;
"""


def freeze(db, peaks, path, name, stop):
    calls = {k: [] for k in RULES}
    frames = []
    original = dict(peaks.execute('SELECT frame,t_s FROM exposures WHERE source=?', (name,)))
    for i, t, gray in stream(path, name, stop):
        if abs(t-original.pop(i)) > 1.e-7:
            raise ValueError('changed timestamp')
        options = list(peaks.execute("""SELECT x1,y1,x2,y2,score,spacing FROM candidates
                      WHERE source=? AND frame=? ORDER BY rank""", (name, i)))
        if len(options) != 12:
            raise ValueError('unexpected candidate pool')
        points = np.asarray(options)
        tic = perf_counter_ns()
        x = features(gray, points[:, :4])
        cost = (perf_counter_ns()-tic)*1.e-6
        db.execute('INSERT INTO frames VALUES (?,?,?,?)', (name, i, t, cost))
        frames.append(i)
        db.executemany('INSERT INTO cues VALUES (?,?,?,?,?,?)',
                       ((name, i, j, *row.tolist()) for j, row in enumerate(x, 1)))
        fixed = {}
        for method in RULES:
            j = select(points[:, 4], x, method)
            candidate = Proposal(*options[j-1])
            calls[method].append((t, [candidate]))
            if j not in fixed:
                fixed[j] = refine(gray, candidate.coords(), 'ring')[0]
            db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?, ?,?)',
                       (name, i, method, j, 0, *fixed[j]))
    if original:
        raise ValueError('missing frame')
    for method, seq in calls.items():
        for frame, (hit, _, _) in zip(frames, follow(seq, 'winner_confirm'), strict=True):
            if hit:
                db.execute('UPDATE decisions SET confirmed=1 WHERE source=? AND frame=? AND method=?',
                           (name, frame, method))


def collect(db, name, confirmed):
    costs = [c for c, in db.execute('SELECT cost_ms FROM frames WHERE source=?', (name,))]
    for method in RULES:
        query = """SELECT frame,rank,spacing_pct,worst_pct FROM scores JOIN decisions
                 USING(source,frame,method) WHERE source=? AND method=? AND confirmed>=?"""
        current = {i: (rank, spacing, err) for i, rank, spacing, err in db.execute(query, (name, method, confirmed))}
        correct = {i for i, (_, _, err) in current.items() if err <= 10.}
        strict = {i for i, (_, _, err) in current.items() if err <= 5.}
        if method == 'original':
            prior, before = current, correct
        overlap = set(current) & set(prior)
        pairs = [abs(r[1]) for r in current.values()]
        changed = db.execute("""SELECT count(*) FROM decisions WHERE source=? AND method=? AND rank>1""",
                             (name, method)).fetchone()[0]
        yield dict(source=name, selection='confirmed' if confirmed else 'current', method=method,
                   processed=len(costs), reranked=changed, scorable=19, issued=len(current),
                   strict=len(strict), correct=len(correct), wrong=len(current)-len(correct),
                   withheld=19-len(current), changed_issued=sum(r[0] > 1 for r in current.values()),
                   matched=len(overlap), fixed=len((correct-before) & overlap),
                   damaged=len((before-correct) & overlap), new_correct=len(correct-overlap),
                   lost_correct=len(before-overlap),
                   spacing_mae_pct=round(float(np.mean(pairs)), 5) if pairs else None,
                   p50_features_ms=round(float(np.median(costs)), 5),
                   p95_features_ms=round(float(np.quantile(costs, .95)), 5))


def run(a, db, stop, rows):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    with read(a.original) as prior, read(a.peaks) as peaks:
        settings = dict(rules=RULES, opencv=cv2.__version__, numpy=np.__version__, threads=1)
        parent = inherit(db, prior, 'exit_refinement_v1', settings,
                         ('source', 'peaks', 'bhx', 'bbu', 'peak_capture', 'exit_centers', 'rear_review'))
        if (parent['settings']['opencv'] != cv2.__version__ or
                parent['tracker']['hashes']['peak_track'] != meta(db)['hashes']['peak_track']):
            raise ValueError('incompatible detector or confirmation code')
        for name in ('bhx', 'bbu'):
            freeze(db, peaks, getattr(a, name), name, stop)
            db.commit()
            print('Replayed', name, flush=True)
        for name, i, confirmed, *xy in prior.execute("""SELECT source,frame,confirmed,x1,y1,x2,y2
                FROM frames JOIN outputs USING(source,frame) WHERE mode='ring'"""):
            reference = db.execute("""SELECT confirmed,x1,y1,x2,y2 FROM decisions
                       WHERE source=? AND frame=? AND method='original'""", (name, i)).fetchone()
            if reference != (confirmed, *xy):
                raise ValueError('original candidate or refinement changed')
    # Open the independent manual reference only after freezing both sequences.
    with read(a.source) as src:
        for name in ('bhx', 'bbu'):
            stop()
            for i, *xy in src.execute("""SELECT frame,x1,y1,x2,y2 FROM frames
                       WHERE source=? AND review='both'""", (name,)):
                for k, *out in db.execute('SELECT method,x1,y1,x2,y2 FROM decisions WHERE source=? AND frame=?',
                                          (name, i)):
                    db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?,?)',
                               (name, i, k, *scale_errors(out, xy)[2:]))
            for confirm in (0, 1):
                rows.extend(collect(db, name, confirm))
    for table, n in [('frames', 829), ('cues', 9948), ('decisions', 829*len(RULES)), ('scores', 38*len(RULES))]:
        if db.execute('SELECT count(*) FROM '+table).fetchone() != (n,):
            raise ValueError('incomplete '+table)


if __name__ == '__main__':
    execute(__doc__, 'rear_symmetry_v1', ('source', 'peaks', 'original', 'bhx', 'bbu'),
            ('rear_symmetry', 'symmetry_study', 'peak_track', 'rear_peaks', 'rear_match', 'exit_centers',
             'peak_capture', 'rear_review', 'pass_checks'), run)
