"""One translation per recording on the frozen single-camera comparisons."""
import numpy as np

from .distinct_study import read
from .pixel_clock import DRAWS
from .projection_anchors import ARMS, BITS
from .projection_direction import CARDINALS, COUNTS, RADIUS, THRESHOLD, summarize, sweep
from .trial_archive import execute, inherit
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE sweeps(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,valid BLOB,
 original INTEGER,stable INTEGER,angles BLOB,total BLOB,retained BLOB,introduced BLOB,
 PRIMARY KEY(id,clock,axis,shift)) WITHOUT ROWID;
"""
SOURCES = ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study')


def retrieve(db, i, name, arm):
    n = DRAWS*3
    blob, mask = db.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock=?
        AND axis=? AND shift=?""", (i, name, *arm)).fetchone()
    delta = unpack(blob, (n, 2), '<f8')
    bits = unpack(mask, (n,), 'u1')
    if (np.any(bits > 15) or np.any(np.isinf(delta))
            or np.any(np.isfinite(delta) != (BITS[bits] >= 2)[:, None])):
        raise ValueError('unexpected score or support')
    return delta, bits


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as original:
        prior = inherit(db, original, 'report_projection_v1',
                        dict(arms=ARMS, counts=COUNTS, radius=RADIUS, cut=THRESHOLD,
                             schedule=[DRAWS, 3], valid='u1', angles='<f8', counts_dtype='<u2',
                             cardinals_rad=CARDINALS.tolist(), angle_axis='right to down',
                             units='1000 pixels / focal length', numpy=np.__version__), SOURCES)
        if (prior['settings']['cut'] != THRESHOLD or prior['settings']['draws'] != DRAWS
                or ARMS[0] != ('control', 0) or DRAWS*3 > 65535):
            raise ValueError('incompatible score or schedule')
        for profile in ('guarded', 'bundled'):
            views = original.execute("""SELECT id,passage,config,profile,signature FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[4] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
            for name in ('shared', 'late100'):
                results = {arm: [] for arm in ARMS}
                for i, *_ in views:
                    stop()
                    x, control = retrieve(original, i, name, ARMS[0])
                    for j, arm in enumerate(ARMS):
                        y, mask = retrieve(original, i, name, arm) if j else (x, control)
                        valid = (mask == control) & (BITS[mask] >= 2)
                        r = sweep(x[valid], y[valid] if j else None)
                        r['valid'] = valid
                        db.execute('INSERT INTO sweeps VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                   (i, name, *arm, pack(valid, 'u1'), r['original'], r['stable'],
                                    pack(r['angles'], '<f8'), *(pack(r[k], '<u2') for k in COUNTS)))
                        results[arm].append(r)
                for arm, records in results.items():
                    rows.extend(summarize(profile, name, arm, groups, records))
                db.commit()
                print('Checked', profile, name, flush=True)
        if len(rows) != 60 or db.execute('SELECT count(*) FROM sweeps').fetchone()[0] != 1100:
            raise ValueError('incomplete angular analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_direction_v1', ('source',),
            ('projection_direction', 'projection_direction_study', 'projection_anchors', *SOURCES), run)
