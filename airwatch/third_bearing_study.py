"""Evaluate the coverage cost of requiring an additional synthetic bearing after recovery."""
from contextlib import ExitStack
from itertools import product
import json

import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS, GRID, evaluate
from .third_bearing import (DEPTH, MIN_SINE, SEED, STATUS, check, classify, correction,
                            evidence, noise, norm, observe, unit)
from .trial_archive import execute, inherit
from .turn_study import pack, unpack
from .witness_study import load_trace, packets

BASELINES = (30, 120, 400, 800)
PIXELS = (0, 1, 3, 6)
LAGS = (0, 20, 100)
DROPS = (0, 25)
OUTCOMES = ('available', 'false', 'forward', 'forward_reverse', 'backward', 'backward_reverse')
DDL = """
CREATE TABLE noise(jitter BLOB,loss BLOB);
CREATE TABLE rigs(id INTEGER PRIMARY KEY,mode TEXT,camera TEXT);
CREATE TABLE trials(id INTEGER REFERENCES rigs,dx INTEGER,dy INTEGER,baseline INTEGER,px INTEGER,
 lag_ms INTEGER,drop_pct INTEGER,status BLOB,reason BLOB,outcome BLOB,
 PRIMARY KEY(id,dx,dy,baseline,px,lag_ms,drop_pct)) WITHOUT ROWID;
"""


def additions(state, locked, change):
    """Never re-evaluate states that the original two-camera track already supported."""
    if state.shape != locked.shape or state.shape != (len(GRID), 6):
        raise ValueError('incompatible timelines')
    for x in (state, locked):
        if not (np.isfinite(x).all(1) | np.isnan(x).all(1)).all():
            raise ValueError('partial optical record')
    old = np.isfinite(locked[:, 0])
    now = np.isfinite(state[:, 0])
    extra = now & ~old
    if not np.array_equal(state[old], locked[old]):
        raise ValueError('changed original states')
    if extra.any() and (change is None or np.any(45+3*np.flatnonzero(extra) < change)):
        raise ValueError('recovered state predates replacement')
    return now, extra


def outcomes(events):
    return pack(np.stack([events[k] for k in OUTCOMES]), 'u1')


def count(status, extra, error, calls, base):
    """Score only after computing the gate. Counts include unusable windows."""
    use = status[:, extra] == 5
    bad = error >= 20.
    ok = calls['available']
    if (ok & ~base['available']).any():
        raise ValueError('post-filter created support')
    n = int(use.sum())
    summary = dict(draws=DRAWS, original_extra=int(extra.sum()), original_large=int(bad.sum()),
                   trials=use.size, passed=n, large_passed=int(use[:, bad].sum()),
                   no_view=int((status == 2).sum()), weak=int((status == 3).sum()),
                   rejected=int((status == 4).sum()),
                   retained_mae_m=round(float(use.sum(0)@error/n), 5) if n else None,
                   windows=len(ok), lost_windows=int((base['available'] & ~ok).sum()))
    for k in OUTCOMES:
        summary[k] = int(calls[k].sum())
        summary['base_'+k] = int(base[k].sum())
        if k != 'available':
            summary['matched_base_'+k] = int((base[k] & ok).sum())
    return summary


def collect(inputs, i, sha, truth):
    locked = unpack(inputs['gates'].execute("SELECT state FROM trials WHERE id=? AND policy='locked'",
                                           (i,)).fetchone()[0], (len(GRID), 6), '<f8')
    data = {}
    radio = packets(inputs['clock'], sha)
    for dx, dy, change, blob, code, residual, directions in inputs['parent'].execute(
            "SELECT dx,dy,change,state,code,residual,unit FROM trials WHERE id=? AND policy='primary'", (i,)):
        state = unpack(blob, (len(GRID), 6), '<f8')
        valid, extra = additions(state, locked, change)
        error = norm(state[extra, :3]-truth[extra])
        ev = evidence(state, radio)
        template = np.broadcast_to(np.where(valid, 0, 1), (DRAWS, len(GRID)))
        reasons, base = check(ev, template)
        ref = evaluate(unpack(residual, (DRAWS*3, 4), '<f8'), unpack(directions, (DRAWS*3, 2), '<f8'))
        if pack(reasons, 'u1') != code or outcomes(base) != outcomes(ref):
            raise ValueError('packet reference changed')
        data[dx, dy] = state[extra, :3], valid, extra, error, ev, base
    if len(data) != 21:
        raise ValueError('different displacement panel')
    return data


def run(a, db, stop, rows):
    db.executescript(DDL)
    jitter, loss = noise()
    db.execute('INSERT INTO noise VALUES (?,?)', (pack(jitter, '<f8'), pack(loss, '<f8')))
    with ExitStack() as stack:
        inputs = {k: stack.enter_context(read(getattr(a, k))) for k in
                  ('parent', 'gates', 'source', 'proj', 'clock')}
        settings = dict(version=1, seed=SEED, codes=STATUS, gate_packet_code=7, calls=OUTCOMES,
                        depth_m=DEPTH, min_sine=MIN_SINE, baselines_m=BASELINES, noise_px=PIXELS,
                        lags_ms=LAGS, missing_pct=DROPS, draws=DRAWS, numpy=np.__version__)
        inherit(db, inputs['parent'], 'substitution_v1', settings, ('gates', 'source', 'proj',
                 'fixed', 'moving', 'clock', 'witness_study', 'pixel_clock', 'turn_study'))
        query = """SELECT id,source,mode,job,trace FROM takes
               WHERE config='raised' AND sky='cold-front' ORDER BY id"""
        takes = list(inputs['source'].execute(query))
        if {r[2] for r in takes} != {'trim', 'similarity'} or len({r[1] for r in takes}) != 1:
            raise ValueError('not the same paired source')
        for i, sha, mode, job, trace in takes:
            stop()
            root = (a.fixed if mode == 'trim' else a.moving).parent
            camera = load_trace(root, job, trace)['cameras']['cam0']
            db.execute('INSERT INTO rigs VALUES (?,?,?)', (i, mode, json.dumps(camera)))
            eye = np.asarray(camera['enu'])
            right = unit(np.array([*camera['right'][:2], 0.]))
            records = np.asarray(inputs['proj'].execute("""SELECT t_s,true_e,true_n,true_u
                       FROM states WHERE sha=? AND mode=? ORDER BY tick""", (sha, mode)).fetchall())
            np.testing.assert_allclose(records[:, 0], GRID, rtol=0., atol=1.e-8)
            truth = records[:, 1:]
            sources = collect(inputs, i, sha, truth)
            for baseline, pixels, lag in product(BASELINES, PIXELS, LAGS):
                stop()
                c = eye + right*baseline
                rays = observe(truth, c, camera['f_px'], jitter, pixels, lag*.001)
                for (dx, dy), (state, valid, extra, error, ev, base) in sources.items():
                    delta = correction(state, eye, c, rays[:, extra])[0]
                    for drop in DROPS:
                        status = classify(valid, extra, delta, loss[:, extra] >= drop*.01)
                        reasons, calls = check(ev, status)
                        db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?)',
                                   (i, dx, dy, baseline, pixels, lag, drop, pack(status, 'u1'),
                                    pack(reasons, 'u1'), outcomes(calls)))
                        rows.append(dict(mode=mode, dx_px=dx, dy_px=dy, baseline_m=baseline, noise_px=pixels,
                                         lag_ms=lag, missing_pct=drop, **count(status, extra, error, calls, base)))
            db.commit()
            print('Measured', mode, flush=True)
    if len(rows) != 4032:
        raise ValueError('missing conditions')


if __name__ == '__main__':
    execute(__doc__, 'third_bearing_v1', ('parent', 'gates', 'source', 'proj', 'fixed', 'moving', 'clock'),
            ('third_bearing', 'third_bearing_study', 'witness_study', 'pixel_clock', 'turn_study'), run)
