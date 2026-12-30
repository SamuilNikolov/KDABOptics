"""Audit repeated false warnings before and after a camera-only motion requirement."""
from collections import defaultdict
from dataclasses import astuple
import json

import numpy as np

from .distinct_study import read
from .field_scale import digest
from .projection_motion import affected_slots, screen
from .projection_thresholds import report_audit
from .report_projection import CASES, CLOCKS, LOCK
from .report_projection_study import locations
from .trial_archive import execute, inherit, meta
from .turn_study import unpack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,seed TEXT,config TEXT,sky TEXT,
 lock_status TEXT,status TEXT,seconds REAL,displacement_px REAL,residual_px REAL,width_px REAL,minimum_px REAL);
CREATE TABLE prefix(id INTEGER REFERENCES views,slot INTEGER,x REAL,y REAL,width REAL,
 PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE counts(id INTEGER REFERENCES views,clock TEXT,rule TEXT,axis TEXT,shift INTEGER,
 available INTEGER,warnings INTEGER,concerns INTEGER,flagged INTEGER,
 paired INTEGER,gained INTEGER,cleared INTEGER,unique_exposures INTEGER,
 PRIMARY KEY(id,clock,rule,axis,shift)) WITHOUT ROWID;
"""


def prefixes(db, src, paths, stop):
    lookup = {sha: folder for group in paths for sha, folder in group.items()}
    for i, profile, passage, seed, config, sky, sig, trace, track, status, top, second in src.execute(
            'SELECT id,profile,passage,seed,config,sky,signature,trace,track,status,top,second FROM views'):
        stop()
        path = lookup[sig]/profile/'motion.json'
        if digest(path) != trace:
            raise ValueError('different detector trace')
        data = json.loads(path.read_bytes())
        frames = {s['slot']: s['views'][0] for s in data['samples'] if s['slot'] < LOCK}
        lock, motion, samples = screen(frames)
        if astuple(lock) != (track, status, top, second):
            raise ValueError('changed original association')
        db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (i, profile, passage, seed, config, sky, status, *astuple(motion)))
        db.executemany('INSERT INTO prefix VALUES (?,?,?,?,?)', ((i, *x) for x in samples))


def count(db, src, gates, i, clock):
    times, labels = src.execute('SELECT slots,audit FROM checks WHERE id=? AND clock=?', (i, clock)).fetchone()
    slots = unpack(times, (288, 4), '<i2')
    tags = unpack(labels, (288, 4), 'u1')
    for axis, m in CASES:
        key = i, clock, axis, m
        x, mask = src.execute('SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                              key).fetchone()
        score = np.linalg.norm(unpack(x, (288, 2), '<f8'), axis=1)
        flags = unpack(mask, (288,), 'u1')
        use = np.isfinite(score)
        suspect = report_audit(flags, tags)
        if not m:
            base, raw, original = use, flags, score
        same = use & base & (flags == raw)
        for rule, cut, alerts, concerns in gates.execute(
                'SELECT rule,cut,alerts,suspect FROM decisions WHERE id=? AND clock=? AND axis=? AND shift=?', key):
            calls = score >= cut
            previous = original >= cut
            if (not np.array_equal(unpack(alerts, (288,), 'u1'), calls)
                    or not np.array_equal(unpack(concerns, (288,), 'u1'), suspect)):
                raise ValueError('parent decisions differ')
            unique = len(affected_slots(flags, tags, slots, calls)) if not m else None
            values = [use, calls, suspect, calls & suspect, same, same & calls & ~previous,
                      same & ~calls & previous]
            db.execute('INSERT INTO counts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (i, clock, rule, axis, m, *(int(v.sum()) for v in values), unique))


def aggregate(db):
    fields = ('available', 'warnings', 'concerns', 'flagged', 'paired', 'gained', 'cleared')
    cells = defaultdict(list)
    for r in db.execute("""SELECT profile,clock,rule,axis,shift,status,passage,seed,config,sky,
              available,warnings,concerns,flagged,paired,gained,cleared,unique_exposures
              FROM counts JOIN views USING(id)"""):
        cells[r[:5]].append(r[5:])
    for (profile, clock, rule, axis, m), group in sorted(cells.items()):
        if len(group) != 55:
            raise ValueError('missing recording')
        row = dict(profile=profile, clock=clock, rule=rule, axis=axis, shift_m=m, scheduled=55*288,
                   retained=sum(r[0] == 'kept' for r in group),
                   brief=sum(r[0] == 'brief' for r in group), weak=sum(r[0] == 'weak' for r in group))
        for label, subset in [('original', group), ('motion', [r for r in group if r[0] == 'kept'])]:
            sums = [sum(r[j] for r in subset) for j in range(5, 12)]
            row.update({label+'_'+k: v for k, v in zip(fields, sums, strict=True)})
            affected = [r for r in subset if r[8]]
            row[label+'_recordings'] = len(affected)
            for k, index in [('passages', 1), ('seeds', 2), ('configs', 3), ('skies', 4)]:
                row[label+'_'+k] = len({r[index] for r in affected})
            row[label+'_largest'] = max((r[8] for r in affected), default=0)
            row[label+'_exposures'] = None if m else sum(r[-1] for r in affected)
        yield row


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.thresholds) as gates, read(a.pairs) as pairs:
        inherit(db, src, 'report_projection_v1', dict(numpy=np.__version__, lock=LOCK, cases=CASES),
                ('pairs', 'original', 'new', 'turn_study', 'report_projection', 'report_projection_study'))
        calibration, own = meta(gates), meta(db)['hashes']
        if (calibration['study'] != 'projection_thresholds_v1'
                or any(own[k] != calibration['hashes'][k] for k in ('source', 'projection_thresholds',
                                                                     'projection_thresholds_study'))):
            raise ValueError('different calibration')
        history = meta(pairs)['weather']['sources']
        paths = [locations(getattr(a, k), history[k]) for k in ('original', 'new')]
        prefixes(db, src, paths, stop)
        for i, in db.execute('SELECT id FROM views ORDER BY id'):
            stop()
            for clock in CLOCKS:
                count(db, src, gates, i, clock)
        rows.extend(aggregate(db))
        if len(rows) != 528 or db.execute('SELECT count(*) FROM counts').fetchone()[0] != 29040:
            raise ValueError('missing conditions')


if __name__ == '__main__':
    execute(__doc__, 'projection_motion_v1', ('source', 'thresholds', 'pairs', 'original', 'new'),
            ('projection_motion', 'projection_motion_study', 'report_projection', 'report_projection_study',
             'projection_thresholds', 'projection_thresholds_study', 'turn_study'), run)
