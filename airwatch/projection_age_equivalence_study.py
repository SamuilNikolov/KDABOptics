"""Reproduce the two archived report ages and compare with horizontal displacement."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, GRID, RECEIPTS
from .projection_age_equivalence import LAG, NAMES, paired_vectors, summarize, treatments
from .projection_anchors import SHAPE
from .report_projection import CUT, evaluate
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,epoch BLOB,slots BLOB,reason BLOB,offset BLOB,mask BLOB,delta BLOB,codes BLOB,
 matched BLOB,errors BLOB);
"""
SOURCES = ('vectors', 'clock', 'projection_anchors', 'projection_anchors_study',
           'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study')


def visit(db, anchors, radio, vec, original, entry):
    i, passage, config, profile, sig, seed, sky, camera = entry
    view = anchors.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone()
    if view != (i, passage, config, profile, sig):
        raise ValueError('unmatched optical record')
    lens = lens_from_record(json.loads(camera), 0, True)
    jitter, noise = radio.execute('SELECT jitter_s,noise FROM passages WHERE id=?', (passage,)).fetchone()
    epoch = RECEIPTS-.5+unpack(jitter, SHAPE, '<f8')
    error = unpack(noise, (*SHAPE, 4), '<f8')[..., :3]
    motion = np.array(vec.execute('SELECT t_s,e,north,up,ve,vn FROM targets WHERE config=? ORDER BY tick',
                                  (config,)).fetchall())
    np.testing.assert_allclose(motion[:, 0], GRID, atol=1e-7, rtol=0.)
    if not ((epoch-LAG >= GRID[0]) & (epoch <= GRID[-1])).all():
        raise ValueError('motion outside sampled trajectory')
    velocity = np.stack([np.interp(epoch, GRID, y) for y in motion[:, 4:].T], axis=-1)
    reports, measurements, checks, prior = [], [], [], []
    for key, name, lag in (('same', 'shared', 0.), ('late100', 'late100', LAG)):
        xyz = np.stack([np.interp(epoch-lag, GRID, y) for y in motion[:, 1:4].T], axis=-1)
        raw, = radio.execute('SELECT reported FROM packets WHERE passage=? AND scenario=?', (passage, key)).fetchone()
        reports.append(unpack(raw, (*SHAPE, 4), '<f8')[..., :3])
        np.testing.assert_allclose(xyz+error, reports[-1], atol=1e-7, rtol=0.)
        slots, measured = anchors.execute('SELECT slots,measured FROM exposures WHERE id=? AND clock=?',
                                         (i, name)).fetchone()
        a, b = original.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?', (i, name)).fetchone()
        np.testing.assert_array_equal(unpack(a, SHAPE, '<i2'), unpack(slots, SHAPE, '<i2'))
        checks.append((a, b))
        measurements.append(unpack(measured, (*SHAPE, 2), '<f8'))
        prior.append(original.execute("""SELECT delta,pairs FROM trials WHERE id=? AND clock=?
                                         AND axis='control' AND shift=0""", (i, name)).fetchone())
    if checks[0] != checks[1]:
        raise ValueError('different observations')
    np.testing.assert_array_equal(*measurements)
    streams, offsets = treatments(*reports, velocity)
    delta, mask = evaluate(lens, streams, measurements[0], unpack(checks[0][1], SHAPE, 'u1'))[:2]
    for j, (v, m) in zip((0, 3), prior):
        np.testing.assert_array_equal(delta[j], unpack(v, (DRAWS, 3, 2), '<f8'))
        np.testing.assert_array_equal(mask[j], unpack(m, (DRAWS, 3), 'u1'))
    codes, ok, errors = paired_vectors(delta, mask)
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (*entry[:7], pack(epoch, '<f8'), *checks[0], pack(offsets, '<f8'), pack(mask, 'u1'),
                pack(delta, '<f8'), pack(codes, 'u1'), pack(ok, 'u1'), pack(errors, '<f8')))
    return mask, codes, ok, errors, offsets, passage, seed


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as anchors, read(a.clock) as radio, read(a.original) as original,
          read(a.vectors) as vectors):
        prior = inherit(db, anchors, 'projection_anchors_v1',
                        dict(streams=NAMES, lag_s=LAG, cut=CUT, clock='shared',
                             components=['older_minus_rearward', 'horizontal_motion', 'height'],
                             units='1000 pixels / focal length', shape=[4, DRAWS, 3, 2],
                             numpy=np.__version__), SOURCES)
        if (prior['hashes']['source'] != meta(db)['hashes']['original']
                or prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py') or prior['settings']['cut'] != CUT):
            raise ValueError('source, lens or threshold changed')
        for profile in ('guarded', 'bundled'):
            data = []
            for entry in original.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera FROM views
                    WHERE profile=? ORDER BY id""", (profile,)):
                stop()
                data.append(visit(db, anchors, radio, vectors, original, entry))
            arrays = [np.asarray(x) for x in zip(*data, strict=True)]
            if len(data) != 55 or len(set(arrays[-2])) != 9 or len(set(arrays[-1])) != 5:
                raise ValueError('incomplete panel')
            rows.append(summarize(profile, *arrays))
            db.commit()


if __name__ == '__main__':
    execute(__doc__, 'projection_age_equivalence_v1', ('source', 'clock', 'original', 'vectors'),
            ('projection_age_equivalence', 'projection_age_equivalence_study', 'projection_anchors',
             'projection_anchors_study', 'projection_terms', 'projection_encounter', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
