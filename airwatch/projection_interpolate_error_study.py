"""Score frozen exposure assignments against simulator positions at two distinct epochs."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import EXTRA, GRID, RECEIPTS
from .projection_interpolate import KINDS, MODES, positions
from .projection_interpolate_error import EPOCHS, EPS, RULES, SUBSETS, summarize, vectors
from .report_projection import CLOCKS
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,times BLOB,kind BLOB,inside BLOB,errors BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, parent, original, terms, radio, targets, item, name):
    i, passage, cfg = item[:3]
    camera, = original.execute('SELECT camera FROM views WHERE id=?', (i,)).fetchone()
    lens = lens_from_record(json.loads(camera), 0, True)
    if lens.model != 1 or item[:6] != terms.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone():
        raise ValueError('incompatible recording')
    shape = 96, 12
    query, ends, w, kind, mask = parent.execute(
        'SELECT query,ends,weight,kind,mask FROM results WHERE id=? AND clock=?', (i, name)).fetchone()
    points = np.full((480, 2), np.nan)
    for slot, x, y in original.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[slot] = (x, y)
    slots = unpack(ends, (4, *shape, 2), '<i2')
    anchors = positions(points, slots[:3], unpack(w, (4, *shape), '<f8')[:3])
    kind = unpack(kind, shape, 'u1')

    # Optical choices are final before the simulator reference enters.
    scenario = CLOCKS[name][0]
    a, b, c = radio.execute("""SELECT jitter_s,noise,reported FROM passages JOIN packets ON id=passage
                             WHERE passage=? AND scenario=?""", (passage, scenario)).fetchone()
    epoch = RECEIPTS-.5-EXTRA[scenario]+unpack(a, shape, '<f8')
    expected = (unpack(c, (*shape, 4), '<f8')-unpack(b, (*shape, 4), '<f8'))[..., :3]
    times = np.stack((unpack(query, shape, '<i2')/240., epoch))
    xyz = np.asarray(targets.execute('SELECT t_s,e,north,up FROM targets WHERE config=? ORDER BY tick',
                                     (cfg,)).fetchall())
    np.testing.assert_allclose(xyz[:, 0], GRID, rtol=0., atol=1e-7)
    if not np.isfinite(times).all() or times.min() < GRID[0] or times.max() > GRID[-1]:
        raise ValueError('time beyond reference')
    locations = np.stack([np.interp(times, GRID, x) for x in xyz[:, 1:].T], axis=-1)
    np.testing.assert_allclose(locations[1], expected, atol=1e-7, rtol=0.)
    if np.any((locations-lens.eye)@lens.R[0] <= 0):
        raise ValueError('reference behind camera')
    reference, inside = lens.project(locations)
    errors = vectors(reference, anchors, lens.f)

    # Reconstruct the prior combined anchor and motion residual on its original report mask.
    time0, s, m, blocks = terms.execute(
        'SELECT epoch_s,slots,mask,terms FROM components WHERE id=? AND clock=?', (i, name)).fetchone()
    np.testing.assert_array_equal(epoch, unpack(time0, shape, '<f8'))
    np.testing.assert_array_equal(slots[0, ..., 0], unpack(s, shape, '<i2'))
    present = unpack(m, (96, 3), 'u1')
    np.testing.assert_array_equal(present, unpack(mask, (4, 5, 96, 3), 'u1')[0, 0])
    keep = (present[..., None] & [1, 2, 4, 8]) > 0
    count = keep.sum(-1)
    included = np.where(keep[..., None], errors[1, 0].reshape(96, 3, 4, 2), 0.)
    mean = included.sum(-2)/np.maximum(count[..., None], 1)
    old = unpack(blocks, (3, 96, 3, 2), '<f8')
    np.testing.assert_allclose(np.where(count[..., None] >= 2, mean, np.nan),
                               old[0]+old[1], rtol=0., atol=1e-7)
    db.execute('INSERT INTO results VALUES (?,?,?,?,?,?)',
               (i, name, pack(times, '<f8'), pack(kind, 'u1'), pack(inside, 'u1'), pack(errors, '<f8')))
    return errors, kind, inside


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as parent, read(a.original) as original, read(a.terms) as terms,
          read(a.clock) as radio, read(a.targets) as targets):
        settings = dict(epochs=EPOCHS, rules=RULES, kinds=KINDS, subsets=SUBSETS, epsilon=EPS,
                        units='1000 pixels divided by focal length', times='seconds', numpy=np.__version__,
                        layout='reference minus optical, epoch by rule by 96 draws by 12 slots by 2 axes')
        prior = inherit(db, parent, 'projection_interpolate_v1', settings,
                        ('clock', 'original', 'projection_interpolate', 'projection_interpolate_study',
                         'pixel_clock', 'report_projection', 'turn_study'))
        other, own = meta(terms), meta(db)
        if (other['study'] != 'projection_terms_v1' or other['hashes']['vectors'] != own['hashes']['targets']
                or any(other['hashes'][s] != own['hashes'][s] for s in ('original', 'clock', 'projection_terms',
                       'projection_terms_study', 'pixel_clock', 'turn_study'))
                or prior['settings']['rate'] != 240 or prior['settings']['modes'] != list(MODES)
                or prior['settings']['kinds'] != list(KINDS) or len(prior['settings']['arms']) != 5
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('unexpected study inputs')
        views = parent.execute('SELECT * FROM views ORDER BY id').fetchall()
        groups = np.array([x[1] for x in views])
        if len(views) != 55 or len(set(groups)) != 9:
            raise ValueError('incomplete panel')
        db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', views)
        for name in ('shared', 'late100'):
            sample = []
            for item in views:
                stop()
                sample.append(visit(db, parent, original, terms, radio, targets, item, name))
            records = [np.stack(x) for x in zip(*sample, strict=True)]
            rows.extend(summarize(name, *records, groups))
            db.commit()
        if len(rows) != 60:
            raise ValueError('incomplete study')


if __name__ == '__main__':
    execute(__doc__, 'projection_interpolate_error_v1', ('source', 'clock', 'original', 'terms', 'targets'),
            ('projection_interpolate_error', 'projection_interpolate_error_study', 'projection_interpolate',
             'projection_interpolate_study', 'projection_terms', 'projection_terms_study', 'pixel_clock',
             'report_projection', 'turn_study'), run)
