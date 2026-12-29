"""Replay the whole path before and after change with no onset cue to either fit."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from .anchor_comparison import write
from .distinct_reports import confirm, summary
from .distinct_study import packet_data, read
from .epoch_path import lookup
from .epoch_path_study import CLOCKS
from .field_scale import digest
from .frozen_pairs import create
from .moving_audit import Q
from .path_fallback import MODES, combine, vote
from .rolling_evidence import CHANGE, N, PRE, decode, encode, marks

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,sky TEXT,
 profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,source TEXT UNIQUE,first_slot INTEGER);
CREATE TABLE histories(id INTEGER REFERENCES takes,draw INTEGER,offset_s REAL,
 PRIMARY KEY(id,draw)) WITHOUT ROWID;
CREATE TABLE bounds(clock TEXT,id INTEGER,draw INTEGER,j INTEGER,latest TEXT,history TEXT,
 project_low_m REAL,project_high_m REAL,path_low_m REAL,path_high_m REAL,
 PRIMARY KEY(clock,id,draw,j),FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE TABLE tests(test INTEGER PRIMARY KEY,clock TEXT,event TEXT,shift_m INTEGER,target INTEGER,
 UNIQUE(clock,event,shift_m));
CREATE TABLE actions(test INTEGER REFERENCES tests,id INTEGER,draw INTEGER,method TEXT,
 packet_vote BLOB,two_of_three BLOB,PRIMARY KEY(test,id,draw,method),
 FOREIGN KEY(id,draw) REFERENCES histories) WITHOUT ROWID;
CREATE VIEW results AS SELECT * FROM actions JOIN tests USING(test)
 JOIN histories USING(id,draw) JOIN takes USING(id);
"""


def meta(db):
    return {k: json.loads(v) for k, v in db.execute('SELECT * FROM meta')}


def prepare(db, source, opt, cost, old, controls, stop):
    prior, control, parent = map(meta, (old, controls, source))
    own = meta(db)['hashes']
    if (prior['study'] != 'epoch_path_v1' or control['study'] != 'distinct_reports_v1'
            or parent['study'] != 'rolling_study_v1'
            or any(own[k] != prior['hashes'][k] for k in
                   ('source', 'optics', 'costs', 'epoch_path', 'rolling_evidence', 'moving_audit'))
            or any(own[k] != control['hashes'][k] for k in
                   ('source', 'distinct_study', 'distinct_reports', 'transition_clock'))):
        raise ValueError('nonmatching archives')
    db.executemany('INSERT INTO meta VALUES (?,?)', [('parent', json.dumps(parent)),
        ('rules', json.dumps(dict(modes=MODES, clocks=CLOCKS, required=2, span=3)))])
    axis = np.array(parent['settings']['axis'])
    for take in source.execute('SELECT * FROM takes ORDER BY id'):
        stop()
        i, sha = take[0], take[-2]
        db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?)', take)
        offsets = list(source.execute('SELECT * FROM histories WHERE id=? ORDER BY draw', (i,)))
        if [r[1] for r in offsets] != list(range(256)):
            raise ValueError('draws changed')
        db.executemany('INSERT INTO histories VALUES (?,?,?)', offsets)
        rows = list(opt.execute("""SELECT tick,t_s,e,north,up,ve,vn,vu FROM epochs
                         WHERE id=? AND method='cap4' ORDER BY tick""", (i,)))
        if [r[:2] for r in rows] != list(enumerate(Q)):
            raise ValueError('query schedule changed')
        states = np.asarray([r[2:] for r in rows], float).reshape(-1, 2, 3)
        done = dict(cost.execute("SELECT slot,finish_s FROM measured WHERE queue='one' AND sha=?", (sha,)))
        finish = np.array([done.get(round(t*30), np.nan) for t in Q])
        packets = list(source.execute("""SELECT draw,j,receipt_s,base_age_s,extra_s,primary_s,
            aux_error_s,missing_draw,reported_m,station_m,relative_s,speed_mps,status
            FROM packets WHERE id=? ORDER BY draw,j""", (i,)))
        if [r[:2] for r in packets] != [(d,j) for d in range(256) for j in range(N)]:
            raise ValueError('incomplete schedule')
        values = np.asarray([r[2:-1] for r in packets], float).reshape(256, N, -1)
        t, base, extra, p, z, u, report, station, frame, speed = values.transpose(2,0,1)
        statuses = np.array([r[-1] for r in packets]).reshape(256, N)
        for clock in CLOCKS:
            stop()
            tag = marks(base, extra, z, u, p, clock)
            age = np.where(np.isfinite(tag), tag, p + .5)
            width = np.where(np.isfinite(tag), .07, .57)
            center = report - station + speed * (frame + age)
            projected = center[..., None] + (speed * width)[..., None] * np.array([-1., 1.])
            projected[statuses != 'used'] = np.nan
            path = np.full_like(projected, np.nan)
            records = []
            for _, draw, offset in offsets:
                if draw % 64 == 0:
                    stop()
                fit = lookup(Q + offset, t[draw], age[draw], width[draw], finish, states, axis)
                reasons = np.where(statuses[draw] == 'lost', 'lost', fit.status)
                path[draw] = report[draw,:,None] - fit.bounds[:,::-1]
                path[draw, reasons != 'used'] = np.nan
                for j in range(N):
                    records.append((clock, i, draw, j, str(statuses[draw,j]), str(reasons[j]),
                                    *projected[draw,j].tolist(), *path[draw,j].tolist()))
            for mode, actual in (('project', projected), ('path', path)):
                loaded = list(old.execute("""SELECT draw,j,low_m,high_m FROM estimates
                    WHERE id=? AND clock=? AND method=? ORDER BY draw,j""", (i, clock, mode)))
                if [r[:2] for r in loaded] != [(d,j) for d in range(256) for j in range(CHANGE,N)]:
                    raise ValueError('unmatched prior estimates')
                ref = np.asarray([r[2:] for r in loaded], float).reshape(256, N-CHANGE, 2)
                np.testing.assert_allclose(actual[:,CHANGE:], ref, atol=1.e-8, rtol=0.)
            db.executemany('INSERT INTO bounds VALUES (?,?,?,?,?,?,?,?,?,?)', records)
        db.commit()
        print('Validated both fits', i, flush=True)


def compare(db, source, controls, stop):
    keys = list(db.execute('SELECT id,draw FROM histories ORDER BY id,draw'))
    t = packet_data(source, keys)[0]
    elapsed = t[:, CHANGE:] - t[:, CHANGE, None] + .05
    late = np.arange(N) >= CHANGE
    for clock in CLOCKS:
        rows = list(db.execute("""SELECT id,draw,j,project_low_m,project_high_m,path_low_m,path_high_m
                   FROM bounds WHERE clock=? ORDER BY id,draw,j""", (clock,)))
        if [r[:3] for r in rows] != [(*key, j) for key in keys for j in range(N)]:
            raise ValueError('missing bounds')
        values = np.asarray([r[3:] for r in rows], float).reshape(len(keys), N, 4)
        estimates = {mode: combine(values[:,:,:2], values[:,:,2:], mode) for mode in MODES}
        for scenario in controls.execute('SELECT * FROM tests WHERE clock=? ORDER BY test', (clock,)):
            stop()
            test, _, event, m, target = scenario
            db.execute('INSERT INTO tests VALUES (?,?,?,?,?)', scenario)
            ref = list(controls.execute("""SELECT id,draw,packet_vote,two_of_three FROM confirms
                             WHERE test=? ORDER BY id,draw""", (test,)))
            if [r[:2] for r in ref] != keys:
                raise ValueError('misaligned controls')
            original, baseline = (decode([r[k] for r in ref]) for k in (2,3))
            delta = m * (~late if event == 'recovery' else late)
            for mode, interval in estimates.items():
                current = vote(interval, delta)
                result = confirm(current, 2, 3)[0]
                if mode == 'project' and (not np.array_equal(current, original)
                                          or not np.array_equal(result, baseline)):
                    raise ValueError('projection control mismatch')
                db.executemany('INSERT INTO actions VALUES (?,?,?,?,?,?)',
                    ((test, i, d, mode, raw, final) for (i,d), raw, final in
                     zip(keys, encode(current).tolist(), encode(result).tolist(), strict=True)))
                labels = current[:,PRE:]
                valid = np.isfinite(interval[:,CHANGE:,0])
                midpoint = interval[:,CHANGE:].mean(-1)
                out = summary(result, target, current, baseline, elapsed)
                yield dict(clock=clock, event=event, shift_m=m, method=mode,
                    usable=int(valid.sum()), midpoint_mae_m=round(float(np.abs(midpoint[valid]).mean()), 5),
                    missing=int((labels == 3).sum()), unresolved=int((labels == 2).sum()),
                    packet_right=int((labels == target).sum()),
                    packet_wrong=int(((labels <= 1) & (labels != target)).sum()), **out)
        db.commit()
        print('Confirmed', clock, flush=True)
    if (db.execute('SELECT count(*) FROM actions').fetchone() != (844800,)
            or db.execute('SELECT count(*) FROM bounds').fetchone() != (199680,)):
        raise ValueError('incomplete results')


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as source, read(a.optics) as opt, read(a.costs) as costs, \
            read(a.old) as old, read(a.controls) as controls:
        prepare(db, source, opt, costs, old, controls, stop)
        rows.extend(compare(db, source, controls, stop))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    inputs = ('source', 'optics', 'costs', 'old', 'controls')
    for k in (*inputs, 'output', 'csv'):
        p.add_argument(k, type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    p.add_argument('--stop-dir', action='append', type=Path, default=[])
    a = p.parse_args()
    proof = a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('fresh output required')
    files = {k:getattr(a,k) for k in inputs}
    for k in ('fallback_study', 'path_fallback', 'epoch_path', 'epoch_path_study', 'rolling_evidence',
              'moving_audit', 'distinct_study', 'distinct_reports', 'transition_clock', 'frozen_pairs',
              'anchor_comparison'):
        files[k] = Path(__file__).with_name(k + '.py')
    out = []
    create(a, 'fallback_study_v1', files, lambda db, stop:run(a, db, stop, out))
    write(a.csv, out)
    with proof.open('x') as f:
        json.dump(dict(version=1, utc=datetime.now(timezone.utc).isoformat(), source=digest(a.output),
                       csv=digest(a.csv), code=digest(Path(__file__))), f)


if __name__ == '__main__':
    main()
