"""Time adaptive landmark searches with independent causal histories per rule."""
from time import perf_counter_ns

import cv2
import numpy as np

from .distinct_study import read
from .exit_centers import refine, scale_errors
from .peak_capture import stream
from .peak_track import follow
from .rear_match import template
from .rear_review import SEED, images
from .scale_window import MAX_GAP, MIN_SCORE, RULES, SPANS, search
from .trial_archive import execute, inherit

DDL = """
CREATE TABLE trials(source TEXT,block INTEGER,method TEXT,frame INTEGER,t_s REAL,
 ordinal INTEGER,mask INTEGER,reason TEXT,elapsed_ms REAL,confirmed INTEGER,winner REAL,
 spacing REAL,n INTEGER,changed INTEGER,archive_changed INTEGER,
 PRIMARY KEY(source,block,method,frame)) WITHOUT ROWID;
CREATE TABLE options(source TEXT,block INTEGER,method TEXT,frame INTEGER,rank INTEGER,
 x1 REAL,y1 REAL,x2 REAL,y2 REAL,score REAL,spacing REAL,
 PRIMARY KEY(source,block,method,frame,rank),
 FOREIGN KEY(source,block,method,frame) REFERENCES trials) WITHOUT ROWID;
CREATE TABLE scores(source TEXT,block INTEGER,method TEXT,frame INTEGER,rank INTEGER,
 worst_pct REAL,spacing_pct REAL,PRIMARY KEY(source,block,method,frame,rank),
 FOREIGN KEY(source,block,method,frame,rank) REFERENCES options) WITHOUT ROWID;
"""


def measure(db, old, path, name, block, ref, stop):
    streams = {k: [] for k in RULES}
    order = list(RULES)[::1 if block == 0 else -1]
    baseline = dict(old.execute('SELECT frame,t_s FROM exposures WHERE source=?', (name,)))
    frames = []
    for j, (i, t, gray) in enumerate(stream(path, name, stop)):
        if j % 10 == 0:
            stop()
        if abs(baseline.pop(i)-t) > 1.e-7:
            raise ValueError('exposure clock changed')
        if not j:
            search(gray, ref, 'all', 0, 0., None)
        frames.append(i)
        start = j % len(order)
        measurements = {}
        for ordinal, k in enumerate(order[start:]+order[:start]):
            last, candidates = streams[k][-1] if j else (t, [])
            previous = candidates[0] if candidates else None
            tic = perf_counter_ns()
            ranked, scales, reason = search(gray, ref, k, j, t-last, previous)
            elapsed = (perf_counter_ns()-tic)*1.e-6
            streams[k].append((t, ranked))
            measurements[k] = ordinal, ranked, scales, reason, elapsed
        control = measurements['all'][1]
        original = old.execute("""SELECT x1,y1,x2,y2 FROM candidates WHERE source=? AND frame=? AND rank=1""",
                               (name, i)).fetchone()
        if not control or original is None:
            raise ValueError('missing full search')
        for k, (ordinal, ranked, scales, reason, elapsed) in measurements.items():
            top = ranked[0] if ranked else None
            db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (name, block, k, i, t, ordinal, sum(1 << s for s in scales), reason, elapsed, 0,
                        top.score if top else None, top.spacing if top else None, len(ranked),
                        int(not top or top.coords() != control[0].coords()),
                        int(not top or top.coords() != original)))
            db.executemany('INSERT INTO options VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                ((name, block, k, i, rank, *p.coords(), p.score, p.spacing) for rank, p in enumerate(ranked, 1)))
    if baseline:
        raise ValueError('missing exposure')
    for k, seen in streams.items():
        for i, (hit, _, _) in zip(frames, follow(seen, 'winner_confirm'), strict=True):
            if hit:
                db.execute("""UPDATE trials SET confirmed=1 WHERE source=? AND block=? AND method=?
                            AND frame=?""", (name, block, k, i))


def review(db, src, path, name, stop):
    labels = {i: xy for i, *xy in src.execute("""SELECT frame,x1,y1,x2,y2 FROM frames
                  WHERE source=? AND review='both'""", (name,))}
    if len(labels) != 19:
        raise ValueError('different review')
    for i, _, gray in stream(path, name, stop):
        if i not in labels:
            continue
        truth = labels.pop(i)
        for b, k, rank, *xy in db.execute("""SELECT block,method,rank,x1,y1,x2,y2 FROM options
                                           WHERE source=? AND frame=?""", (name, i)):
            point = refine(gray, xy, 'ring')[0]
            _, _, scale, _, _, worst = scale_errors(point, truth)
            db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?,?)', (name, b, k, i, rank, worst, scale))
    if labels:
        raise ValueError('incomplete review')


def summarize(db, name, block):
    for k in RULES:
        args = (name, block, k)
        rows = list(db.execute("""SELECT frame,t_s,mask,changed,archive_changed,elapsed_ms FROM trials
                 WHERE source=? AND block=? AND method=? ORDER BY frame""", args))
        cost = np.array([r[-1] for r in rows])
        budget = float(np.median(np.diff([r[1] for r in rows]))*1000.)
        # Serial FIFO replay with actual release intervals. Only the search is timed.
        end = 0.
        elapsed = {}
        for i, t, _, _, _, ms in rows:
            end = max(t*1000., end)+ms
            elapsed[i] = end-t*1000.
        options = list(db.execute("""SELECT frame,rank,confirmed,worst_pct FROM scores
                JOIN trials USING(source,block,method,frame) WHERE source=? AND block=? AND method=?""", args))
        possible = {i for i, _, _, w in options if w <= 10.}
        hits = {i for i, j, _, w in options if j == 1 and w <= 10.}
        confirmed = {i for i, j, c, _ in options if j == 1 and c}
        if k == 'all':
            original = hits
            available = possible
        yield dict(source=name, block=block, method=k, processed=len(rows),
                   full=sum(r[2] == (1 << len(SPANS))-1 for r in rows),
                   mean_scales=round(float(np.mean([r[2].bit_count() for r in rows])), 3),
                   changed=sum(r[3] for r in rows), archive_changed=sum(r[4] for r in rows),
                   budget_ms=round(budget, 4),
                   search_p50_ms=round(float(np.median(cost)), 4),
                   search_p95_ms=round(float(np.quantile(cost, .95)), 4),
                   search_total_s=round(float(cost.sum()/1000.), 4),
                   over_budget=int((cost > budget).sum()), fifo_late=sum(e > budget for e in elapsed.values()),
                   reviewed=19, possible=len(possible), lost_possible=len(available-possible),
                   added_possible=len(possible-available), correct=len(hits), fixed=len(hits-original),
                   damaged=len(original-hits), confirmed_correct=len(confirmed & hits),
                   confirmed_wrong=len(confirmed-hits), withheld=19-len(confirmed),
                   timely_correct=sum(elapsed[i] <= budget for i in confirmed & hits))


def run(a, db, stop, rows):
    cv2.setNumThreads(1)
    db.executescript(DDL)
    settings = dict(methods=RULES, score=MIN_SCORE, gap_s=MAX_GAP, blocks=2, threads=1,
                    opencv=cv2.__version__, numpy=np.__version__)
    with read(a.source) as src, read(a.peaks) as old:
        parent = inherit(db, old, 'peak_capture_v1', settings, ('source', 'bhx', 'bbu',
                         'rear_review', 'rear_match', 'peak_capture', 'rear_peaks', 'rear_contrast'))
        if parent['settings']['opencv'] != cv2.__version__:
            raise ValueError('different decoder')
        xy = src.execute('SELECT x1,y1,x2,y2 FROM frames WHERE source=? AND frame=?', SEED).fetchone()
        gray = next(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) for i, x in images(a.bhx, 'bhx', stop) if i == SEED[1])
        ref = template(gray, xy)
        for b in range(2):
            for name in (('bhx', 'bbu') if b == 0 else ('bbu', 'bhx')):
                stop()
                measure(db, old, getattr(a, name), name, b, ref, stop)
                db.commit()
                print('Timed', b, name, flush=True)
        for name in ('bhx', 'bbu'):
            stop()
            review(db, src, getattr(a, name), name, stop)
            for b in range(2):
                rows.extend(summarize(db, name, b))
    if len(rows) != 16 or db.execute('SELECT count(*) FROM trials').fetchone() != (6632,):
        raise ValueError('missing trial')


if __name__ == '__main__':
    execute(__doc__, 'scale_window_v1', ('source', 'peaks', 'bhx', 'bbu'),
            ('scale_window', 'scale_window_study', 'rear_review', 'rear_match', 'peak_capture', 'rear_peaks',
             'rear_contrast', 'peak_track', 'exit_centers', 'pass_checks'), run)
