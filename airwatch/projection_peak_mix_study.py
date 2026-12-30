"""Compare incomplete and complete unshifted encounters without refitting thresholds."""
import numpy as np

from .distinct_study import read
from .projection_peak import NAMES, RULES, SHAPE
from .projection_peak_mix import FIELDS, strata, summarize
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT,withheld INTEGER);
CREATE TABLE strata(id INTEGER REFERENCES views,clock TEXT,counts BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.peak) as parent, read(a.weight) as check:
        previous = inherit(db, parent, 'projection_peak_v1',
                           dict(fields=FIELDS, shape=[4, 65, 5], dtype='<i2', rules=RULES, numpy=np.__version__),
                           ('projection_peak', 'projection_peak_study', 'projection_repeats', 'turn_study'))
        ref = meta(check)
        if (ref['study'] != 'projection_common_weight_v1'
                or ref['hashes']['transfer'] != previous['hashes']['check']
                or previous['settings']['rules'] != list(RULES) or SHAPE != (3, 65, 96, 3)):
            raise ValueError('incompatible original panels')
        views = check.execute('SELECT * FROM views ORDER BY id').fetchall()
        if [v[:5] for v in views] != parent.execute('SELECT * FROM views ORDER BY id').fetchall():
            raise ValueError('incorrect withholding sample')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
        omit = np.array([bool(v[-1]) for v in views])
        for clock in NAMES:
            records = []
            for i, *_ in views:
                stop()
                c, d = parent.execute('SELECT code,data FROM results WHERE id=? AND clock=?', (i, clock)).fetchone()
                code = unpack(c, (len(RULES), *SHAPE), 'u1')[:, 0]
                data = unpack(d, (len(RULES), *SHAPE[:-1], 4), 'u1')[:, 0]
                counts = np.stack([strata(x) for x in code])
                np.testing.assert_array_equal(counts[..., :2], data[..., 2:].sum(-2))
                records.append(counts)
                db.execute('INSERT INTO strata VALUES (?,?,?)', (i, clock, pack(counts, '<i2')))
            for j, panel in enumerate(np.stack(records, axis=1)):
                rows.extend(summarize(clock, RULES[j], panel, omit))
            db.commit()


if __name__ == '__main__':
    execute(__doc__, 'projection_peak_mix_v1', ('peak', 'weight'),
            ('projection_peak_mix', 'projection_peak_mix_study', 'projection_peak', 'projection_peak_study',
             'projection_repeats', 'turn_study'), run)
