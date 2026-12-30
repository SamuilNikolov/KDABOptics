"""Rank the three image scores without selecting thresholds."""
import numpy as np

from .distinct_study import read
from .projection_rank import ARMS, RULES, rank, summarize
from .report_projection import CLOCKS
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE counts(id INTEGER REFERENCES views,clock TEXT,point TEXT,matched BLOB,peers BLOB,
 wins BLOB,ties BLOB,increased BLOB,decreased BLOB,gain2 BLOB,loss2 BLOB,
 PRIMARY KEY(id,clock,point)) WITHOUT ROWID;
"""
SOURCES = ('source', 'projection_axes', 'projection_axes_study', 'projection_anchors',
           'report_projection', 'pixel_clock', 'turn_study')
FIELDS = ('matched', 'peers', 'wins', 'ties', 'increased', 'decreased', 'gain2', 'loss2')


def replay(anchors, axes, i, name, point):
    if point not in ('measured', 'reference'):
        raise ValueError('unknown optical point')
    fields = []
    for arm in ARMS:
        b, x, y = anchors.execute("""SELECT mask,measured,reference FROM decisions
            WHERE id=? AND clock=? AND axis=? AND shift=?""", (i, name, *arm)).fetchone()
        fields.append((unpack(b, (96, 3), 'u1'), unpack(x if point == 'measured' else y, (96, 3, 2), '<f8')))
    mask, delta = (np.stack(t) for t in zip(*fields, strict=True))
    prior, = axes.execute('SELECT masks FROM warnings WHERE id=? AND clock=?', (i, name)).fetchone()
    np.testing.assert_array_equal(mask, unpack(prior, mask.shape, 'u1'))
    return rank(delta, mask)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.axes) as axes, read(a.source) as anchors:
        prior = inherit(db, axes, 'projection_axes_v1',
                        dict(arms=ARMS, clocks=CLOCKS, rules=RULES, fields=FIELDS, dtype='u1',
                             shape=[len(ARMS), 96, 3], index_grid=[6, 16], numpy=np.__version__), SOURCES)
        if prior['settings']['arms'] != [list(k) for k in ARMS] or tuple(prior['settings']['bits']) != RULES:
            raise ValueError('incompatible original panel')
        for profile in ('guarded', 'bundled'):
            views = axes.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in CLOCKS:
                for point in ('measured', 'reference'):
                    records = []
                    for i, *_ in views:
                        stop()
                        r = replay(anchors, axes, i, name, point)
                        if any(v.max() > 255 or v.min() < 0 for v in r.values()):
                            raise ValueError('unexpected per-history count')
                        db.execute('INSERT INTO counts VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                   (i, name, point, *(pack(r[k], 'u1') for k in FIELDS)))
                        records.append(r)
                    rows.extend(summarize(profile, name, point, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 240 or db.execute('SELECT count(*) FROM counts').fetchone()[0] != 880:
            raise ValueError('incomplete rank analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_rank_v1', ('source', 'axes'),
            ('projection_rank', 'projection_rank_study', *SOURCES[1:]), run)
