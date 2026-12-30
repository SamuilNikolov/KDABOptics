"""Check the conditioning of repeated bearing-plane comparisons on fixed optical tracks."""
import numpy as np

from .distinct_study import read
from .projection_vector import FIELDS, evaluate, summarize
from .report_projection import CASES, CLOCKS, inject
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


ARMS = tuple(k for k in CASES if abs(k[1]) in (0, 25))
DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE estimates(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,data BLOB,
 PRIMARY KEY(id,clock,axis,shift)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.bearings) as src, read(a.clock) as radio, read(a.source) as source:
        parent = inherit(db, src, 'projection_bearing_v1',
                         dict(arms=ARMS, clocks=CLOCKS, fields=FIELDS, shape=[96, 4, 7], dtype='<f8',
                              numpy=np.__version__, order=['first', 'second', 'third', 'complete']),
                         ('source', 'clock', 'projection_bearing', 'projection_bearing_study',
                          'report_projection', 'turn_study'))
        if parent['settings']['arms'] != list(map(list, ARMS)):
            raise ValueError('different bearing conditions')
        for profile in ('guarded', 'bundled'):
            views = source.execute("""SELECT id,passage,config,profile,signature,seed FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name, (scenario, _) in CLOCKS.items():
                cells = {arm: [] for arm in ARMS}
                for i, g, *_ in views:
                    stop()
                    b, = src.execute('SELECT bearings FROM exposures WHERE id=? AND clock=?',
                                     (i, name)).fetchone()
                    bearings = unpack(b, (96, 12, 2), '<f8')
                    u, = radio.execute('SELECT unit FROM packets WHERE passage=? AND scenario=?',
                                       (g, scenario)).fetchone()
                    truth = inject(np.zeros((96, 12, 3)), unpack(u, (96, 12, 2), '<f8'), ARMS)
                    for arm, offsets in zip(ARMS, truth, strict=True):
                        key = (i, name, *arm)
                        m, d = src.execute("""SELECT mask,z_m FROM measurements WHERE id=? AND clock=?
                            AND axis=? AND shift=?""", key).fetchone()
                        mask = unpack(m, (96, 3), 'u1')
                        data = evaluate(bearings, unpack(d, (96, 12), '<f8'), mask, offsets[..., :2])
                        db.execute('INSERT INTO estimates VALUES (?,?,?,?,?,?)', (*key, m, pack(data, '<f8')))
                        cells[arm].append((mask, data))
                arrays = {arm: tuple(map(np.stack, zip(*group, strict=True))) for arm, group in cells.items()}
                for arm in ARMS:
                    rows.extend(summarize(profile, name, arm, arrays[arm], arrays[ARMS[0]], groups, seeds))
                db.commit()
        if len(rows) != 80 or db.execute('SELECT count(*) FROM estimates').fetchone()[0] != 2200:
            raise ValueError('missing vector estimates')


if __name__ == '__main__':
    execute(__doc__, 'projection_vector_v1', ('bearings', 'clock', 'source'),
            ('projection_vector', 'projection_vector_study', 'projection_bearing', 'projection_bearing_study',
             'report_projection', 'turn_study'), run)
