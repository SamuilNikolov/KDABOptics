"""Measure whether earlier camera bearings can guard against losing a stereo track."""
from hashlib import sha256
import json
from time import perf_counter_ns

import numpy as np

from . import second_lock
from .distinct_study import read
from .live_delivery import select_motion
from .live_group_audit import replay
from .pixel_clock import DRAWS, evaluate, optical, windows
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack
from .witness_gate import accepted, witness

RULES = ('locked', 'guard', 'replace', 'bearing', 'tight', 'repeat')
DDL = """
CREATE TABLE checks(id INTEGER,slot INTEGER,n INTEGER,span INTEGER,error REAL,scale REAL,
 cost_us REAL,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE actions(id INTEGER,policy TEXT,slot INTEGER,decision TEXT,
 PRIMARY KEY(id,policy,slot)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,policy TEXT,state BLOB,used BLOB,residual BLOB,unit BLOB,
 PRIMARY KEY(id,policy)) WITHOUT ROWID;
"""


def load_trace(root, job, trace):
    raw = (root/f'job{job:03d}'/'motion.json').read_bytes()
    if sha256(raw).hexdigest() != trace:
        raise ValueError('unmatched detector trace')
    data = json.loads(raw)
    return dict(summary={'edge': data['summary']['edge']}, cameras=data['cameras'],
                samples=[dict(slot=r['slot'], views=r['views']) for r in data['samples']])


def observations(samples, key):
    return np.asarray([(r['slot'], *d['anchor_px'], d['width_px']) for r in samples
                       for d in r['views'][0] if d['track'] == key[0]], float).reshape(-1, 4)


def recover(db, i, data):
    group, traces = replay(data)
    key, first = select_motion(traces)
    samples = data['samples']
    proposals, _ = second_lock.windows(group, traces, samples)
    points = observations(samples, key)
    measurements = {}
    for s, proposal in proposals.items():
        start = perf_counter_ns()
        c = witness(group.lenses[0], s, proposal.prediction, points)
        cost = (perf_counter_ns()-start)/1.e3
        measurements[s] = c
        db.execute('INSERT INTO checks VALUES (?,?,?,?,?,?,?)', (i, s, c.count, c.span,
                   c.error if np.isfinite(c.error) else None, c.scale if np.isfinite(c.scale) else None, cost))
    outcomes = {}
    for policy in RULES:
        pred = np.full((131, 6), np.nan)
        events = []
        if policy == 'locked':
            for s, row in traces[key].items():
                if first <= s <= 435 and s % 3 == 0 and row['prediction'] is not None:
                    pred[(s-45)//3] = row['prediction'].ravel()
        else:
            keep = {s: p for s, p in proposals.items()
                    if policy in ('replace', 'guard') or accepted(policy, p, measurements, proposals)}
            method = 'guard' if policy == 'guard' else 'replace'
            _, replies, log = second_lock.follow(group, traces, samples, keep, method)
            events = [(s, reason) for s, *_, reason in log]
            events.extend((s, 'witness_failed') for s in proposals if s not in keep)
            for s, (_, answer, _) in replies.items():
                if answer is not None:
                    pred[(s-45)//3] = answer.ravel()
        db.executemany('INSERT INTO actions VALUES (?,?,?,?)',
                       ((i, policy, s, label) for s, label in events))
        outcomes[policy] = pred, [s for s, k in events if k == 'replace']
    return outcomes


def packets(clock, source):
    row = clock.execute("""SELECT age_s,kept,reported,unit FROM takes
             JOIN packets USING(passage) JOIN clocks USING(passage,scenario)
             JOIN passages ON passages.id=takes.passage
             WHERE source=? AND rig='moving' AND scenario='same' AND arm='shared'""",
             (source,)).fetchone()
    dims = DRAWS, 12
    return (unpack(row[0], dims, '<f8'), unpack(row[1], dims, 'u1').astype(bool),
            unpack(row[2], (*dims, 4), '<f8'), unpack(row[3], (*dims, 2), '<f8'))


def comparison(state, packets):
    age, kept, radio, unit = packets
    image, code = optical(state, age, kept)
    return code, windows(radio-image, code == 0), windows(unit, code == 0)


def stats(state, control, truth, trial, base):
    def mean(x):
        return round(float(np.mean(x)), 5) if len(x) else None
    def valid(x):
        return np.isfinite(x).all(1)
    old = valid(control)
    new = valid(state)
    common = old & new
    if not np.array_equal(control[common], state[common]):
        raise ValueError('changed originally supported positions')
    out = dict(scheduled=len(state), supported=int(new.sum()), lost=int((old & ~new).sum()))
    for prefix, mask in [('all', new), ('gained', new & ~old)]:
        x, y = state[mask], truth[mask]
        position = np.linalg.norm(x[:, :3]-y[:, :3], axis=1)
        velocity = np.linalg.norm(x[:, 3:]-y[:, 3:], axis=1)
        speed = np.linalg.norm(x[:, 3:5], axis=1)-np.linalg.norm(y[:, 3:5], axis=1)
        out.update({prefix+'_'+k: v for k, v in dict(n=len(x), position_m=mean(position),
            over20_m=int((position >= 20.).sum()), height_m=mean(abs(x[:, 2]-y[:, 2])),
            velocity_mps=mean(velocity), speed_mps=mean(abs(speed))).items()})
    old = evaluate(*base[1:])
    events = evaluate(*trial[1:])
    out.update(scheduled_windows=len(trial[1]), lost_windows=int((old['available'] & ~events['available']).sum()))
    for k, event in events.items():
        out[k] = int(event.sum())
        out['new_'+k] = int((event & ~old['available']).sum())
    return out


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.proj) as proj, read(a.clock) as clock:
        parent = inherit(db, src, 'acquisition_v1', dict(rules=RULES, scenario='same', arm='shared'),
                         ('fixed', 'moving', 'live_group', 'live_delivery', 'live_pair',
                          'pixel_audit', 'live_group_audit', 'stereo_stream'))
        own = meta(db)['hashes']
        if (parent['hashes']['source'] != own['proj']
                or parent['parent']['hashes']['second_lock'] != own['second_lock']
                or meta(clock)['study'] != 'pixel_clock_v1'
                or any(meta(clock)['hashes'][k] != own[k] for k in ('turn_study', 'pixel_clock'))
                or meta(clock)['grid']['parent']['hashes']['projective'] != own['proj']):
            raise ValueError('different trajectory or detector source')
        for i, source, mode, actor, sky, job, trace in src.execute(
                'SELECT id,source,mode,aircraft,sky,job,trace FROM takes ORDER BY id'):
            stop()
            root = (a.fixed if mode == 'trim' else a.moving).parent
            outcomes = recover(db, i, load_trace(root, job, trace))
            # No reports, actor labels or simulated trajectory enter the recovery policies.
            radio = packets(clock, source)
            truth = np.asarray(proj.execute("""SELECT true_e,true_n,true_u,true_ve,true_vn,true_vu
                    FROM states WHERE sha=? AND mode=? ORDER BY tick""", (source, mode)).fetchall())
            for name, (state, changes) in outcomes.items():
                if name in RULES[:3]:
                    original = mode if name == 'locked' else mode+'_'+name
                    values = proj.execute("""SELECT e,north,up,ve,vn,vu FROM states
                        WHERE sha=? AND mode=? ORDER BY tick""", (source, original))
                    np.testing.assert_allclose(state, np.asarray(values.fetchall(), float), rtol=0., atol=1.e-7)
                trial = comparison(state, radio)
                if name == 'locked':
                    base = trial
                db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?)', (i, name, pack(state, '<f8'),
                           pack(trial[0], 'u1'), pack(trial[1], '<f8'), pack(trial[2], '<f8')))
                result = stats(state, outcomes['locked'][0], truth, trial, base)
                rows.append(dict(mode=mode, aircraft=actor, sky=sky, policy=name,
                                 changes=len(changes), first_s=min(changes)/30. if changes else None, **result))
            db.commit()
            if i % 6 == 0:
                print('Measured', i, flush=True)
    if len(rows) != 30*len(RULES):
        raise ValueError('incomplete cohort')


if __name__ == '__main__':
    execute(__doc__, 'witness_gate_v1', ('source', 'proj', 'fixed', 'moving', 'clock'),
            ('witness_gate', 'witness_study', 'second_lock', 'live_group', 'live_delivery', 'live_pair',
             'live_group_audit', 'pixel_audit', 'stereo_stream', 'pixel_clock', 'turn_study'), run)
