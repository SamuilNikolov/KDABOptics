"""Partition missing support on the original single-camera report grid."""
from collections import defaultdict

import numpy as np

from .distinct_study import read
from .projection_support import REASONS, USABLE, before_projection, partition, summarize
from .report_projection import CASES, CLOCKS, CUT, Lock
from .report_projection_study import packets
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,lock_status TEXT);
CREATE TABLE screen(id INTEGER REFERENCES views,clock TEXT,initial BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
CREATE TABLE checks(id INTEGER,clock TEXT,axis TEXT,shift INTEGER,windows BLOB,warnings BLOB,
 PRIMARY KEY(id,clock,axis,shift),FOREIGN KEY(id,clock) REFERENCES screen) WITHOUT ROWID;
"""


def take(db, src, clock, i, passage, lock, recorded, chosen, name, cells):
    age, kept, _ = packets(clock, passage, name)
    slots, tags = src.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?', (i, name)).fetchone()
    shape = age.shape
    initial = before_projection(lock, recorded, chosen, age, kept, unpack(slots, shape, '<i2'),
                                unpack(tags, shape, 'u1'))
    db.execute('INSERT INTO screen VALUES (?,?,?)', (i, name, pack(initial, 'u1')))
    for axis, m in CASES:
        key = i, name, axis, m
        x, pairs, out = src.execute('SELECT delta,pairs,outside FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                                    key).fetchone()
        reports, reasons, mask = partition(initial, unpack(out, shape, 'u1').astype(bool))
        score = np.linalg.norm(unpack(x, (*mask.shape, 2), '<f8'), axis=-1)
        if (not np.array_equal(mask, unpack(pairs, mask.shape, 'u1'))
                or not np.array_equal(reasons == USABLE, np.isfinite(score))):
            raise ValueError('different window support')
        alerts = score >= CUT
        db.execute('INSERT INTO checks VALUES (?,?,?,?,?,?)', (*key, pack(reasons, 'u1'), pack(alerts, 'u1')))
        cells[axis, m].append((reports, reasons, mask, alerts, passage))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.projection) as src, read(a.source) as clock:
        inherit(db, src, 'report_projection_v1',
                dict(numpy=np.__version__, codes=REASONS, cut=CUT, cases=CASES),
                ('source', 'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        for profile in ('bundled', 'guarded'):
            views = list(src.execute("""SELECT id,passage,track,status,top,second,available FROM views
                                     WHERE profile=? ORDER BY id""", (profile,)))
            db.executemany('INSERT INTO views VALUES (?,?,?,?)', ((v[0], profile, v[1], v[3]) for v in views))
            if len(views) != 55 or len({v[1] for v in views}) != 9:
                raise ValueError('incomplete panel')
            for name in CLOCKS:
                cells = defaultdict(list)
                for i, passage, track, status, top, second, data in views:
                    stop()
                    lock = Lock(track, status, top, second)
                    recorded = unpack(data, (480,), 'u1').astype(bool)
                    chosen = np.array([s for s, in src.execute('SELECT slot FROM observations WHERE id=? ORDER BY slot',
                                                               (i,))], int)
                    take(db, src, clock, i, passage, lock, recorded, chosen, name, cells)
                for (axis, m), group in cells.items():
                    reports, reasons, mask, alarms, passages = map(np.stack, zip(*group))
                    shape = len(group), -1
                    reasons, mask, alarms = (x.reshape(shape) for x in (reasons, mask, alarms))
                    if not m:
                        base = reasons, mask, alarms
                    stats = summarize(reports.reshape(shape), reasons, mask, alarms, *base, passages)
                    rows.append(dict(profile=profile, clock=name, axis=axis, shift_m=m, **stats))
                db.commit()
    if len(rows) != 264 or db.execute('SELECT count(*) FROM checks').fetchone()[0] != 14520:
        raise ValueError('missing conditions')


if __name__ == '__main__':
    execute(__doc__, 'projection_support_v1', ('projection', 'source'),
            ('projection_support', 'projection_support_study', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
