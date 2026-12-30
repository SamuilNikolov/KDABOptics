"""Reconcile per-block camera responses and complete 12-receipt encounter replays."""
import numpy as np

from .distinct_study import read
from .projection_encounter import CASES, CUT, code_blocks, summarize
from .report_projection import CLOCKS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE blocks(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,code BLOB,
 PRIMARY KEY(id,clock,axis,shift)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as orig:
        prior = inherit(db, orig, 'report_projection_v1',
                        dict(cases=CASES, clocks=CLOCKS, cut=CUT, reference=['along', 25],
                             codes=['unavailable', 'quiet', 'warning'], dtype='u1',
                             shape=[96, 3], numpy=np.__version__),
                        ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['settings']['cases'] != list(map(list, CASES)) or prior['settings']['cut'] != CUT
                or prior['settings']['draws'] != 96):
            raise ValueError('changed original panel')
        for profile in ('guarded', 'bundled'):
            views = orig.execute("""SELECT id,passage,config,profile,signature,seed FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in CLOCKS:
                cases = {}
                for axis, m in CASES:
                    stop()
                    records = []
                    for i, *_ in views:
                        b, x = orig.execute("""SELECT pairs,delta FROM trials WHERE id=? AND clock=?
                            AND axis=? AND shift=?""", (i, name, axis, m)).fetchone()
                        mask = unpack(b, (96, 3), 'u1')
                        code = code_blocks(mask, unpack(x, (96, 3, 2), '<f8'))
                        db.execute('INSERT INTO blocks VALUES (?,?,?,?,?,?)',
                                   (i, name, axis, m, b, pack(code, 'u1')))
                        records.append((mask, code))
                    cases[axis, m] = tuple(np.stack(x) for x in zip(*records, strict=True))
                rows.extend(summarize(profile, name, groups, seeds, cases))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 264 or db.execute('SELECT count(*) FROM blocks').fetchone()[0] != 14520:
            raise ValueError('incomplete encounter study')


if __name__ == '__main__':
    execute(__doc__, 'projection_encounter_v1', ('source',),
            ('projection_encounter', 'projection_encounter_study', 'projection_anchors', 'projection_terms',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
