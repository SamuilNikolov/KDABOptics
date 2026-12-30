"""Aggregate the three disjoint windows at each frozen cutoff without selecting a new one."""
import numpy as np

from .distinct_study import read
from .projection_common_encounter import FIELDS, outcomes, summarize
from .projection_common_transfer import RULES, SHAPE
from .projection_repeats import ARMS, MEASURES, NAMES
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE encounters(id INTEGER REFERENCES views,clock TEXT,data BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, parent, repeats, original, i, name):
    key = i, name
    raw, = parent.execute('SELECT code FROM results WHERE id=? AND clock=?', key).fetchone()
    code = unpack(raw, (len(RULES), *SHAPE), 'u1')
    m, c, counts = repeats.execute('SELECT mask,code,counts FROM outcomes WHERE id=? AND clock=?', key).fetchone()
    mask = unpack(m, SHAPE, 'u1')
    np.testing.assert_array_equal(code[0], unpack(c, SHAPE, 'u1'))
    for j, arm in enumerate(ARMS):
        blobs = original.execute('SELECT mask,code FROM blocks WHERE id=? AND clock=? AND axis=? AND shift=?',
                                 (*key, *arm)).fetchone()
        for x, b in zip((mask[j, 0], code[0, j, 0]), blobs, strict=True):
            np.testing.assert_array_equal(x, unpack(b, SHAPE[2:], 'u1'))
    data = outcomes(code, mask)
    check = unpack(counts, (len(MEASURES), *SHAPE[:2]), '<i2')
    np.testing.assert_array_equal(data[0, ..., 3].sum(-1), check[MEASURES.index('full_event')])
    np.testing.assert_array_equal(data[0, 0, ..., 2].sum(-1), check[MEASURES.index('full_support'), 0])
    db.execute('INSERT INTO encounters VALUES (?,?,?)', (*key, pack(data, 'u1')))
    return data, mask


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.transfer) as parent, read(a.repeats) as repeats, read(a.original) as orig:
        prior = inherit(db, parent, 'projection_common_transfer_v1',
                        dict(fields=FIELDS, shape=[len(RULES), *SHAPE[:-1], len(FIELDS)], dtype='u1',
                             rules=RULES, clocks=NAMES, arms=ARMS, numpy=np.__version__),
                        ('repeats', 'projection_common_transfer', 'projection_common_transfer_study',
                         'projection_repeats', 'turn_study'))
        ref = meta(orig)
        if (ref['study'] != 'projection_encounter_v1' or ref['hashes']['source'] != prior['hashes']['projection']
                or prior['settings']['rules'] != list(RULES) or SHAPE != (3, 65, 96, 3)
                or meta(repeats)['settings']['endpoints'] != list(MEASURES)):
            raise ValueError('incompatible original panel')
        views = parent.execute('SELECT * FROM views ORDER BY id').fetchall()
        if views != repeats.execute('SELECT * FROM views ORDER BY id').fetchall():
            raise ValueError('recording mismatch')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
        groups = np.array([v[1] for v in views])
        records, masks = [], []
        for name in NAMES:
            results = []
            for i, *_ in views:
                stop()
                results.append(visit(db, parent, repeats, orig, i, name))
            x, m = map(np.stack, zip(*results, strict=True))
            records.append(x)
            masks.append(m)
            db.commit()
        stop()
        rows.extend(summarize(np.stack(records), np.stack(masks), groups))


if __name__ == '__main__':
    execute(__doc__, 'projection_common_encounter_v1', ('transfer', 'repeats', 'original'),
            ('projection_common_encounter', 'projection_common_encounter_study', 'projection_common_transfer',
             'projection_common_transfer_study', 'projection_repeats', 'turn_study'), run)
