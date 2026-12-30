"""Separate changes in quiet coverage from directional response in fixed camera recordings."""
import numpy as np

from .distinct_study import read
from .projection_mix import CELLS, classify, summarize
from .projection_repeats import ARMS, DRAWS, MEASURES, NAMES, REPEATS
from .trial_archive import execute, inherit
from .turn_study import unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE seeds(passage INTEGER,replicate INTEGER,seed INTEGER UNIQUE,PRIMARY KEY(passage,replicate));
CREATE TABLE joint(id INTEGER REFERENCES views,clock TEXT,replicate INTEGER,unavailable INTEGER,
 control_warning INTEGER,neither INTEGER,along_only INTEGER,right_only INTEGER,both INTEGER,
 PRIMARY KEY(id,clock,replicate)) WITHOUT ROWID;
CREATE VIEW linked AS SELECT * FROM joint JOIN views USING(id) JOIN seeds USING(passage,replicate);
"""


def counts(mask, code, prior):
    shape = (3, REPEATS+1, 3*DRAWS)
    result = classify(unpack(code, shape, 'u1'), unpack(mask, shape, 'u1'))
    missing, control, _, along, right, both = result.T
    totals = unpack(prior, (len(MEASURES), 3, REPEATS+1), '<i2')
    for axis, value in enumerate((control, along+both, right+both)):
        np.testing.assert_array_equal(totals[0, axis], 3*DRAWS-missing)
        np.testing.assert_array_equal(totals[1, axis], value)
    return result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.repeats) as source:
        parent = inherit(db, source, 'projection_repeats_v1',
                         dict(cells=CELLS, direction='right_minus_along', weights='pooled_minus_equal'),
                         ('projection_repeats', 'projection_repeats_study', 'turn_study'))
        settings = parent['settings']
        if any(settings[k] != v for k, v in dict(arms=list(map(list, ARMS)), clocks=list(NAMES),
               repeats=REPEATS, original_index=0, draws=DRAWS, endpoints=list(MEASURES), cut=5.).items()):
            raise ValueError('different parent design')
        views = source.execute('SELECT id,passage,config,seed,sky FROM views ORDER BY id').fetchall()
        lookup = {v[0]: v[1]-1 for v in views}
        if len(lookup) != 55 or set(lookup.values()) != set(range(9)):
            raise ValueError('missing passages')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
        db.executemany('INSERT INTO seeds VALUES (?,?,?)',
                       source.execute('SELECT passage,replicate,seed FROM seeds'))
        for clock in NAMES:
            cells = np.zeros((9, REPEATS+1, len(CELLS)), dtype=np.int64)
            for i, g in lookup.items():
                stop()
                row = source.execute('SELECT mask,code,counts FROM outcomes WHERE id=? AND clock=?',
                                     (i, clock)).fetchone()
                if not row:
                    raise ValueError('missing clock or view')
                values = counts(*row)
                cells[g] += values
                db.executemany('INSERT INTO joint VALUES (?,?,?,?,?,?,?,?,?)',
                               [(i, clock, j, *v) for j, v in enumerate(values.tolist())])
            rows.extend(summarize(clock, cells))
        if db.execute('SELECT count(*) FROM linked').fetchone()[0] != 55*len(NAMES)*(REPEATS+1):
            raise ValueError('incomplete seed links')


if __name__ == '__main__':
    execute(__doc__, 'projection_mix_v1', ('repeats',),
            ('projection_mix', 'projection_mix_study', 'projection_repeats', 'projection_repeats_study',
             'turn_study'), run)
