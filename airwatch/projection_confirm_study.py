"""Test scheduled confirmation on the measured single-camera onset archive."""
from collections import defaultdict

import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS
from .projection_confirm import ARMS, CUT, LAGS, STATUS, decisions, summarize
from .report_projection import CLOCKS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,profile TEXT,passage INTEGER,seed TEXT);
CREATE TABLE outcomes(id INTEGER REFERENCES views,clock TEXT,shape TEXT,axis TEXT,shift INTEGER,
 lag INTEGER,status BLOB,first_s BLOB,last_s BLOB,opportunities BLOB,shared BLOB,
 PRIMARY KEY(id,clock,shape,axis,shift,lag)) WITHOUT ROWID;
"""
SOURCES = ('projection_onset', 'projection_onset_study', 'pixel_clock', 'turn_study',
           'report_projection', 'report_projection_study')
TYPES = dict(status='u1', first='u1', last='u1', opportunities='u1', shared='i1')


def records(db, i, name):
    items = []
    for arm in ARMS:
        rec = db.execute("""SELECT score,mask,status,first_s,last_s FROM exposures
            JOIN decisions USING (id,clock,shape,axis,shift)
            WHERE id=? AND clock=? AND shape=? AND axis=? AND shift=? AND rule='fixed'""",
            (i, name, *arm)).fetchone()
        items.append(rec)
    fields = [np.stack([unpack(b, (DRAWS, 9) if j < 2 else (DRAWS,), 'u1' if j else '<f8')
                        for b in blocks]) for j, blocks in enumerate(zip(*items, strict=True))]
    for lag in LAGS:
        result = decisions(fields[0], fields[1], lag)
        if lag == 0:
            for k, x in zip(('status', 'first', 'last'), fields[2:], strict=True):
                np.testing.assert_array_equal(result[k], x)
        yield lag, result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as original:
        prior = inherit(db, original, 'projection_onset_v1',
                        dict(arms=ARMS, clocks=CLOCKS, cut=CUT, lags_s=LAGS, codes=STATUS, draws=DRAWS,
                             types=TYPES, no_pair=-1, numpy=np.__version__), SOURCES)
        if (prior['settings']['cut'] != CUT or prior['settings']['draws'] != DRAWS
                or tuple(prior['settings']['codes']) != STATUS):
            raise ValueError('incompatible original onset decisions')
        for profile in ('guarded', 'bundled'):
            views = original.execute("""SELECT id,profile,passage,seed FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            if len(views) != 55 or len({v[2] for v in views}) != 9 or len({v[3] for v in views}) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?)', views)
            groups = np.repeat([v[2] for v in views], DRAWS)
            seeds = np.repeat([v[3] for v in views], DRAWS)
            for name in CLOCKS:
                blocks = defaultdict(list)
                for i, *_ in views:
                    stop()
                    for lag, result in records(original, i, name):
                        for j, arm in enumerate(ARMS):
                            db.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                       (i, name, *arm, lag, *(pack(result[k][j], dt) for k, dt in TYPES.items())))
                            blocks[arm, lag].append({k: x[j] for k, x in result.items()})
                for arm in ARMS:
                    shape, axis, m = arm
                    for lag in LAGS:
                        item = {k: np.concatenate([r[k] for r in blocks[arm, lag]]) for k in TYPES}
                        if not lag:
                            ref = item
                        for h in (4, 8):
                            r = summarize(ref, item, lag, m != 0, h, groups, seeds)
                            rows.append(dict(profile=profile, clock=name, shape=shape, axis=axis, shift_m=m, **r))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 432 or db.execute('SELECT count(*) FROM outcomes').fetchone()[0] != 11880:
            raise ValueError('incomplete confirmation analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_confirm_v1', ('source',),
            ('projection_change', 'projection_confirm', 'projection_confirm_study', *SOURCES), run)
