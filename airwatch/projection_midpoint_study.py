"""Recover the signed midpoint components from matched localization vectors."""
import numpy as np

from .distinct_study import read
from .projection_interpolate import KINDS, MODES
from .projection_midpoint import EPOCHS, EPS, FIELDS, WEIGHTS, split, summarize
from .trial_archive import execute, inherit, meta
from .turn_study import unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE midpoints(id INTEGER REFERENCES views,draw INTEGER,slot INTEGER,lo INTEGER,hi INTEGER,
 query_s REAL,original_s REAL,older_s REAL,
 query_diff REAL,query_opt REAL,query_motion REAL,
 original_diff REAL,original_opt REAL,original_motion REAL,
 older_diff REAL,older_opt REAL,older_motion REAL,
 PRIMARY KEY(id,draw,slot)) WITHOUT ROWID;
"""


def visit(db, source, brackets, i):
    streams = []
    for name in ('shared', 'late100'):
        t, k, inside, e = source.execute(
            'SELECT times,kind,inside,errors FROM results WHERE id=? AND clock=?', (i, name)).fetchone()
        q, ends, weight, orig = brackets.execute(
            'SELECT query,ends,weight,kind FROM results WHERE id=? AND clock=?', (i, name)).fetchone()
        kind = unpack(k, (1152,), 'u1')
        use = np.flatnonzero(kind == KINDS.index('midpoint'))
        slots = unpack(ends, (4, 1152, 2), '<i2')[:, use]
        lo, hi = slots[2].T
        times = unpack(t, (2, 1152), '<f8')[:, use].T
        query = unpack(q, (1152,), '<i2')[use]
        if (not np.array_equal(unpack(orig, (1152,), 'u1'), kind)
                or not unpack(inside, (2, 1152), 'u1')[:, use].all()
                or np.any(unpack(weight, (4, 1152), '<f8')[2, use] != .5)
                or np.any(slots[:2] != slots[2].T[..., None]) or np.any(hi <= lo)
                or np.any(query != (lo+hi)*4) or np.any(query/240. != times[:, 0])):
            raise ValueError('inconsistent midpoint')
        errors = unpack(e, (2, 3, 1152, 2), '<f8').transpose(2, 0, 1, 3)[use]
        streams.append((use, lo, hi, times, errors))
    use, lo, hi, times, err = streams[0]
    for x, y in zip(streams[0][:3], streams[1][:3], strict=True):
        np.testing.assert_array_equal(x, y)
    other, old = streams[1][3:]
    np.testing.assert_array_equal(times[:, 0], other[:, 0])
    np.testing.assert_array_equal(err[:, 0], old[:, 0])
    np.testing.assert_allclose(times[:, 1]-other[:, 1], .1, rtol=0., atol=1.e-12)
    values = split(np.concatenate([err, old[:, 1:]], axis=1))
    seen = {}
    for j, k in enumerate(use):
        key = int(lo[j]), int(hi[j])
        sample = (float(times[j, 0]), *err[j, 0].ravel().tolist())
        if seen.setdefault(key, sample) != sample:
            raise ValueError('different observations for same pair')
        db.execute('INSERT INTO midpoints VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (i, *divmod(int(k), 12), *key, *times[j].tolist(), float(other[j, 1]),
                    *values[j].ravel().tolist()))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as source, read(a.brackets) as brackets:
        settings = dict(epochs=EPOCHS, epsilon=EPS, fields=FIELDS, weights=WEIGHTS,
                        units='scaled image coordinates and seconds', numpy=np.__version__)
        prior = inherit(db, source, 'projection_interpolate_error_v1', settings,
                        ('projection_interpolate_error', 'projection_interpolate_error_study',
                         'projection_interpolate', 'projection_interpolate_study', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['brackets']
                or prior['settings']['rules'] != list(MODES[:3]) or prior['settings']['kinds'] != list(KINDS)
                or prior['settings']['epochs'] != ['query', 'measurement']):
            raise ValueError('unexpected archive')
        views = source.execute('SELECT * FROM views ORDER BY id').fetchall()
        if len(views) != 55 or views != brackets.execute('SELECT * FROM views ORDER BY id').fetchall():
            raise ValueError('incompatible recording panel')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', views)
        for view in views:
            stop()
            visit(db, source, brackets, view[0])
        data = db.execute("""SELECT passage,id,lo,hi,query_diff,query_opt,query_motion,original_diff,
                            original_opt,original_motion,older_diff,older_opt,older_motion
                            FROM midpoints JOIN views USING(id) ORDER BY id,draw,slot""").fetchall()
        if len(data) != 13613:
            raise ValueError('incomplete midpoint set')
        rows.extend(summarize(np.array([x[:4] for x in data]), np.array([x[4:] for x in data]).reshape(-1, 3, 3)))


if __name__ == '__main__':
    execute(__doc__, 'projection_midpoint_v1', ('source', 'brackets'),
            ('projection_midpoint', 'projection_midpoint_study', 'projection_interpolate_error',
             'projection_interpolate_error_study', 'projection_interpolate', 'projection_interpolate_study',
             'turn_study'), run)
