"""Separate optical, timing and report contributions in the measured camera panel."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, GRID, RECEIPTS
from .projection_terms import CUT, SUBSETS, TERMS, separate, subsets, summarize
from .report_projection import CLOCKS, FPS
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE components(id INTEGER REFERENCES views,clock TEXT,epoch_s BLOB,slots BLOB,mask BLOB,
 outside BLOB,terms BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
SOURCES = ('vectors', 'clock', 'projection_anchors', 'projection_anchors_study',
           'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study')
TYPES = dict(epoch='<f8', slots='<i2', mask='u1', outside='u1', terms='<f8')


def replay(anchors, radio, lens, trajectory, i, passage, name):
    key = CLOCKS[name][0]
    row = radio.execute("""SELECT jitter_s,noise,reported FROM passages JOIN packets ON id=passage
        WHERE passage=? AND scenario=?""", (passage, key)).fetchone()
    shape = DRAWS, 12
    epoch = RECEIPTS-.5-EXTRA[key]+unpack(row[0], shape, '<f8')
    error, reported = [unpack(x, (*shape, 4), '<f8')[..., :3] for x in row[1:]]
    origin = reported-error

    def position(t):
        if np.any((t < GRID[0]) | (t > GRID[-1])) or not np.isfinite(t).all():
            raise ValueError('reference outside time grid')
        return np.stack([np.interp(t, GRID, y) for y in trajectory.T], axis=-1)

    np.testing.assert_allclose(origin, position(epoch), rtol=0., atol=1e-7)
    if np.any((origin-lens.eye)@lens.R[0] <= 0):
        raise ValueError('projection behind camera')
    c, visible = lens.project(origin)
    d, inside = lens.project(reported)
    slots, aa, bb = anchors.execute("""SELECT slots,measured,reference FROM exposures
        WHERE id=? AND clock=?""", (i, name)).fetchone()
    slots = unpack(slots, shape, '<i2')
    a, b = [unpack(x, (*shape, 2), '<f8') for x in (aa, bb)]
    used = slots >= 0
    if used.any():
        point, seen = lens.project(position(slots[used]/FPS))
        if not seen.all():
            raise ValueError('exposure reference outside sensor')
        np.testing.assert_allclose(b[used], point, atol=1.e-7, rtol=0.)
    mask, measured, reference = anchors.execute("""SELECT mask,measured,reference FROM decisions
        WHERE id=? AND clock=? AND axis='control' AND shift=0""", (i, name)).fetchone()
    mask = unpack(mask, (DRAWS, 3), 'u1')

    def bits(flags):
        return np.packbits(flags.reshape(DRAWS, 3, 4), axis=-1, bitorder='little')[..., 0]

    np.testing.assert_array_equal(mask, bits(used & inside))
    outside = bits(used & inside & ~visible)
    points = [uv.reshape(DRAWS, 3, 4, 2) for uv in (a, b, c, d)]
    terms = separate(*points, mask, lens.f)
    vectors = subsets(terms)
    for code, blob in [(7, measured), (6, reference)]:
        prior = unpack(blob, (DRAWS, 3, 2), '<f8')
        np.testing.assert_allclose(vectors[code], prior, atol=1e-10, rtol=0.)
        np.testing.assert_array_equal(np.linalg.norm(vectors[code], axis=-1) >= CUT,
                                      np.linalg.norm(prior, axis=-1) >= CUT)
    return dict(epoch=epoch, slots=slots, mask=mask, outside=outside, terms=terms)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as anchors, read(a.clock) as radio, read(a.original) as original,
          read(a.vectors) as vectors):
        prior = inherit(db, anchors, 'projection_anchors_v1',
                        dict(terms=TERMS, subsets=SUBSETS, cut=CUT, types=TYPES, clocks=CLOCKS,
                             units='1000 pixels / focal length', shape=[3, DRAWS, 3, 2],
                             numpy=np.__version__), SOURCES)
        if (prior['hashes']['source'] != meta(db)['hashes']['original']
                or prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py') or prior['settings']['cut'] != CUT):
            raise ValueError('source, lens or threshold changed')
        for profile in ('guarded', 'bundled'):
            views = original.execute("""SELECT id,passage,config,profile,signature,seed,camera FROM views
                WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', [v[:6] for v in views])
            for name in CLOCKS:
                records = []
                for i, passage, cfg, _, sig, _, camera in views:
                    stop()
                    match = anchors.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone()
                    if match != (i, passage, cfg, profile, sig):
                        raise ValueError('unmatched view')
                    lens = lens_from_record(json.loads(camera), 0, True)
                    xyz = np.asarray(vectors.execute("""SELECT t_s,e,north,up FROM targets
                        WHERE config=? ORDER BY tick""", (cfg,)).fetchall())
                    np.testing.assert_allclose(xyz[:, 0], GRID, rtol=0., atol=1e-7)
                    result = replay(anchors, radio, lens, xyz[:, 1:], i, passage, name)
                    db.execute('INSERT INTO components VALUES (?,?,?,?,?,?,?)',
                               (i, name, *(pack(result[k], dt) for k, dt in TYPES.items())))
                    records.append(result)
                rows.extend(summarize(profile, name, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, flush=True)
        if len(rows) != 64 or db.execute('SELECT count(*) FROM components').fetchone()[0] != 440:
            raise ValueError('incomplete component analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_terms_v1', ('source', 'clock', 'original', 'vectors'),
            ('projection_terms', 'projection_terms_study', *SOURCES[2:]), run)
