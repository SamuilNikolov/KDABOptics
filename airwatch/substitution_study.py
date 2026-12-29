"""How much metric error can survive a simulated second-camera substitution?"""
import numpy as np

from . import second_lock
from .distinct_study import read
from .live_delivery import select_motion
from .live_group_audit import replay
from .substitution import scores, shifted
from .trial_archive import execute, inherit
from .turn_study import pack, unpack
from .witness_study import load_trace, observations, packets, comparison, stats

SHIFTS = [(0, 0)] + [(v, 0) if axis == 0 else (0, v) for axis in (0, 1)
                     for v in (-40, -20, -10, -5, -2, 2, 5, 10, 20, 40)]
METHODS = dict(primary=None, both20=.20, both10=.10, both05=.05)
DDL = """
CREATE TABLE polls(id INTEGER,dx INTEGER,dy INTEGER,slot INTEGER,reason TEXT,votes INTEGER,
 a90 REAL,scale REAL,b50 REAL,PRIMARY KEY(id,dx,dy,slot)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,dx INTEGER,dy INTEGER,policy TEXT,change INTEGER,
 state BLOB,code BLOB,residual BLOB,unit BLOB,PRIMARY KEY(id,dx,dy,policy)) WITHOUT ROWID;
"""


def finite(x):
    return x if np.isfinite(x) else None


def evaluate(db, i, data, key, first, dx, dy):
    edited = shifted(data, key[1], (dx, dy))
    group, traces = replay(edited)
    if select_motion(traces) != (key, first):
        raise ValueError('changed original designation')
    samples = edited['samples']
    proposals, polls = second_lock.windows(group, traces, samples)
    a = observations(samples, key)
    b = np.asarray([(s, *r['anchor_px'], r['width_px']) for s, _, r in group.tracks[key].matches])
    checks = {s: scores(group.lenses, s, p.prediction, a, b) for s, p in proposals.items()}
    for s, *_, count, reason in polls:
        values = (None, None, None)
        if s in checks:
            check, prior = checks[s]
            values = tuple(map(finite, (check.error, check.scale, prior)))
        db.execute('INSERT INTO polls VALUES (?,?,?,?,?,?,?,?,?)', (i, dx, dy, s, reason, count, *values))
    candidates = {}
    for policy, threshold in METHODS.items():
        allowed = {s: p for s, p in proposals.items() if checks[s][0].accepts()
                   and (threshold is None or checks[s][1] <= threshold)}
        _, answers, log = second_lock.follow(group, traces, samples, allowed, 'replace')
        state = np.full((131, 6), np.nan)
        for s, (_, answer, _) in answers.items():
            if answer is not None:
                state[(s-45)//3] = answer.ravel()
        changes = [s for s, *_, reason in log if reason == 'replace']
        if len(changes) > 1:
            raise ValueError('expected at most one recovery')
        candidates[policy] = state, changes[0] if changes else None
    return candidates, len(proposals)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.gates) as previous, read(a.source) as src, read(a.proj) as proj, read(a.clock) as clock:
        settings = dict(offsets_px=SHIFTS, rules=METHODS)
        inherit(db, previous, 'witness_gate_v1', settings, ('source', 'proj', 'clock', 'fixed', 'moving',
                'witness_gate', 'witness_study', 'second_lock', 'live_group', 'live_delivery',
                'live_pair', 'live_group_audit', 'pixel_audit', 'stereo_stream', 'pixel_clock', 'turn_study'))
        query = """SELECT id,source,mode,job,trace,a,b,first_slot FROM takes
                   WHERE config='raised' AND sky='cold-front' ORDER BY id"""
        for i, source, mode, job, trace, a_id, b_id, first in src.execute(query):
            stop()
            root = (a.fixed if mode == 'trim' else a.moving).parent
            data = load_trace(root, job, trace)
            ids = {d['track'] for r in data['samples'] for d in r['views'][1]}
            if b_id not in ids or len(ids) != 2:
                raise ValueError('expected one alternative to initial B')
            baselines = {k: unpack(raw, (131, 6), '<f8') for k, raw in previous.execute(
                         'SELECT policy,state FROM trials WHERE id=?', (i,))}
            radio = packets(clock, source)
            truth = np.asarray(proj.execute("""SELECT true_e,true_n,true_u,true_ve,true_vn,true_vu
                    FROM states WHERE sha=? AND mode=? ORDER BY tick""", (source, mode)).fetchall())
            control = baselines['locked']
            ref = comparison(control, radio)
            for dx, dy in SHIFTS:
                stop()
                trials, n = evaluate(db, i, data, (a_id, b_id), first, dx, dy)
                for k, (state, change) in trials.items():
                    trial = comparison(state, radio)
                    if dx == dy == 0 and k == 'primary':
                        np.testing.assert_array_equal(state, baselines['bearing'])
                    db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?)',
                               (i, dx, dy, k, change, pack(state, '<f8'), pack(trial[0], 'u1'),
                                pack(trial[1], '<f8'), pack(trial[2], '<f8')))
                    rows.append(dict(mode=mode, dx_px=dx, dy_px=dy, policy=k, proposals=n,
                                     accepted=int(change is not None), change_s=change/30. if change else None,
                                     **stats(state, control, truth, trial, ref)))
            db.commit()
            print('Checked', mode, flush=True)
    if len(rows) != 2*len(METHODS)*len(SHIFTS):
        raise ValueError('incomplete substitution cohort')


if __name__ == '__main__':
    execute(__doc__, 'substitution_v1', ('gates', 'source', 'proj', 'fixed', 'moving', 'clock'),
            ('substitution', 'substitution_study', 'witness_gate', 'witness_study', 'second_lock',
             'live_group', 'live_delivery', 'live_pair', 'live_group_audit', 'pixel_audit',
             'stereo_stream', 'pixel_clock', 'turn_study'), run)
