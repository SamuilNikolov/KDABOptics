"""Audit locked and rejected stereo tracks across moving and fixed camera controls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from .acquisition import N, REASONS, STATES, annotate, capture, reason
from .distinct_study import read
from .field_scale import digest
from .trial_archive import execute, inherit

DDL = """
CREATE TABLE takes(id INTEGER PRIMARY KEY,source TEXT,mode TEXT,config TEXT,sky TEXT,aircraft TEXT,
 start_s REAL,seed_hex TEXT,job INTEGER,trace TEXT,first_slot INTEGER,a INTEGER,b INTEGER,
 UNIQUE(source,mode));
CREATE TABLE frames(id INTEGER REFERENCES takes,slot INTEGER,present INTEGER,ready INTEGER,
 seen_a INTEGER,candidate_b INTEGER,reserved INTEGER,x REAL,y REAL,z REAL,locked INTEGER,
 PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE scoring(id INTEGER,slot INTEGER,in_view INTEGER,near_a INTEGER,near_b INTEGER,
 primary_near INTEGER,candidate_near INTEGER,reason TEXT,PRIMARY KEY(id,slot),
 FOREIGN KEY(id,slot) REFERENCES frames) WITHOUT ROWID;
CREATE TABLE fits(id INTEGER,slot INTEGER,n INTEGER,status TEXT,PRIMARY KEY(id,slot),
 FOREIGN KEY(id,slot) REFERENCES frames) WITHOUT ROWID;
"""


def process(db, src, i, cell, root):
    source, mode, shot, sky, actor, start, seed, job, trace = cell
    raw = (root/f'job{job:03d}'/'motion.json').read_bytes()
    if sha256(raw).hexdigest() != trace:
        raise ValueError('unmatched detector trace')
    data = json.loads(raw)
    info = data['summary']
    if (info['mode'], info['shot'], info['sky'], info['profile']) != (mode, shot, sky, 'Guarded 811'):
        raise ValueError('different recording')
    lenses, key, first, primary, cand, locked, supported, peers = capture(data)
    ref = (source, mode)
    original = set(src.execute('SELECT slot,track_a,track_b FROM pairs WHERE sha=? AND mode=?', ref))
    states = set(src.execute("""SELECT 45+3*tick FROM states
        WHERE sha=? AND mode=? AND status='supported'""", ref))
    if original != {(s, *key) for s in locked if s >= first} or states != {(s,) for s in supported}:
        raise ValueError('original association or state changed')
    db.execute('INSERT INTO takes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)', (i, *cell, first, *key))
    available = {r['slot']: int(r['available']) for r in data['samples']}
    checks = Counter()
    counts = Counter()
    for s in range(N):
        b, x, y, z = cand.get(s, (None, None, None, None))
        db.execute('INSERT INTO frames VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   (i, s, int(s in available), available.get(s), int(s in primary),
                    b, int(b in peers), x, y, z, int(s in locked)))
        if 45 <= s <= 435 and s % 3 == 0:
            n = sum(k in locked for k in range(s-60, s+1))
            status = ('before_lock' if s < first else 'no_image' if s not in available
                      else 'supported' if s in supported else 'sparse' if n < 24 else 'rejected')
            db.execute('INSERT INTO fits VALUES (?,?,?,?)', (i, s, n, status))
            checks[status] += 1
    inside, (left, right) = annotate(data, lenses, shot)
    near_a, near_b = {k for k, _ in left}, {k for k, _ in right}
    for s in range(N):
        b = cand[s][0] if s in cand else None
        a_ok = (s, key[0]) in left
        b_ok = (s, b) in right
        status = reason(s in available, inside[s], available.get(s), s in near_a, s in near_b,
                        a_ok, b, key[1], b_ok)
        db.execute('INSERT INTO scoring VALUES (?,?,?,?,?,?,?,?)',
                   (i, s, int(inside[s]) if s in available else None, int(s in near_a),
                    int(s in near_b), int(a_ok), int(b_ok), status))
        if s >= first:
            counts[status] += 1
    return dict(mode=mode, shot=shot, aircraft=actor, sky=sky, first_slot=first,
                post_lock=N-first, **{k: counts[k] for k in REASONS},
                **{'fits_'+k: checks[k] for k in STATES})


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src:
        settings = dict(reasons=REASONS, fits=STATES, slots=N, hz=30, poll_starts=195)
        previous = inherit(db, src, 'projective_audit_v1', settings, ('live_group', 'live_group_audit',
                           'live_pair', 'live_delivery', 'pixel_audit', 'stereo_stream'))
        if previous['hashes']['plan'] != digest(a.moving):
            raise ValueError('different moving camera plan')
        for name in ('flight', 'optics'):
            if digest(Path(__file__).resolve().parents[1]/(name+'.py')) != previous['hashes'][name]:
                raise ValueError('different geometry')
        query = """SELECT sha,mode,config,sky,aircraft,start_s,seed_hex,job,trace
                FROM runs JOIN sources USING(sha) WHERE mode IN ('trim','similarity')
                ORDER BY config,sky,mode"""
        for i, cell in enumerate(src.execute(query), 1):
            stop()
            parent = a.moving if cell[1] == 'similarity' else a.fixed
            rows.append(process(db, src, i, cell, parent.parent))
            db.commit()
            if i % 6 == 0:
                print('Audited', i, flush=True)
    if len(rows) != 30 or db.execute('SELECT count(*) FROM fits').fetchone() != (3930,):
        raise ValueError('incomplete cohort')


if __name__ == '__main__':
    execute(__doc__, 'acquisition_v1', ('source', 'fixed', 'moving'),
            ('acquisition', 'acquisition_study', 'live_group', 'live_group_audit', 'live_pair',
             'live_delivery', 'pixel_audit', 'stereo_stream'), run)
