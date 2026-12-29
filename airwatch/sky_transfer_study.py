"""Transfer fixed lighting calibrations onto each moving-camera sky."""
import json

import numpy as np

from .anchor_depth import adjust
from .anchor_depth_study import Take, describe, fit, measurements, reports, score
from .distinct_study import read
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

PRESETS = ('backlight', 'cold-front', 'high-noon', 'sunset', 'three-decks')
SELECTORS = ('known', 'pooled', 'median', *PRESETS)
MODELS = ('mean', 'huber')
DDL = """
CREATE TABLE trials(id INTEGER,model TEXT,preset TEXT,state BLOB,reason BLOB,
 PRIMARY KEY(id,model,preset)) WITHOUT ROWID;
"""


def select(name, known, choices, pooled):
    if name == 'known':
        return choices[known]
    if name == 'pooled':
        return pooled
    if name == 'median':
        # All adjustments are collinear for a given stereo observation.
        return np.median(np.stack([choices[s] for s in PRESETS]), axis=0)
    return choices[name]


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.depth) as depth, read(a.source) as clock, read(a.grid) as grid,
          read(a.moving) as moving, read(a.cues) as cues, read(a.vectors) as truth):
        settings = dict(selectors=SELECTORS, models=MODELS, scenario='same', arm='shared')
        inherit(db, depth, 'anchor_depth_v1', settings, ('source', 'grid', 'moving', 'cues', 'vectors',
                'anchor_depth', 'anchor_depth_study', 'pixel_clock', 'turn_study', 'grid_fit', 'stereo_stream'))
        passage = dict(clock.execute('SELECT id,passage FROM takes'))
        takes = [Take(*row, passage[row[0]]) for row in grid.execute("""SELECT id,rig,sky,seed,aircraft,
             start_s,config,first_slot,original_id FROM takes WHERE rig='moving' ORDER BY id""")]
        states, target, radio = {}, {}, {}
        for t in takes:
            stop()
            i = t.i
            slots, raw, _, _, f = measurements(t, None, moving, cues)
            missing = {s for s, in grid.execute("SELECT slot FROM fits WHERE id=? AND status='no_image'", (i,))}
            calibration = {s: json.loads(m) for s, m in depth.execute(
                'SELECT sky,model FROM models WHERE seed=?', (t.seed,))}
            baseline = {k: unpack(x, (131, 6), '<f8') for k, x in depth.execute(
                'SELECT method,state FROM trials WHERE id=?', (i,))}
            target[i] = np.asarray(truth.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                WHERE config=? ORDER BY tick""", (t.config,)).fetchall())
            radio[i] = reports(clock, t.passage, 'same')
            states[i] = {'cap4': baseline['cap4']}
            for method in MODELS:
                choices = {s: adjust(raw, f, calibration[s], method) for s in PRESETS}
                pooled = adjust(raw, f, calibration['all'], method)
                for name in SELECTORS:
                    points = select(name, t.sky, choices, pooled)
                    x, code = fit(t, slots, points, missing)
                    if name in ('known', 'pooled'):
                        np.testing.assert_array_equal(x, baseline[method if name == 'pooled' else 'sky_'+method])
                    states[i][method, name] = x
                    db.execute('INSERT INTO trials VALUES (?,?,?,?,?)',
                               (i, method, name, pack(x, '<f8'), pack(code, 'u1')))
            db.commit()
        for sky in ['all', *sorted({t.sky for t in takes})]:
            stop()
            ids = [t.i for t in takes if sky in (t.sky, 'all')]
            ref = np.concatenate([states[i]['cap4'] for i in ids])
            actual = np.concatenate([target[i] for i in ids])
            def merge(key):
                results = [score(states[i][key], radio[i]) for i in ids]
                return {k: np.concatenate([r[k] for r in results]) for k in results[0]}
            old = merge('cap4')
            for method in MODELS:
                for name in SELECTORS:
                    state = np.concatenate([states[i][method, name] for i in ids])
                    stats = describe(state, ref, actual, merge((method, name)), old)
                    rows.append(dict(sky=sky, method=method, preset=name, recordings=len(ids), **stats))
    if len(rows) != 64 or db.execute('SELECT count(*) FROM trials').fetchone() != (240,):
        raise ValueError('missing comparisons')


if __name__ == '__main__':
    execute(__doc__, 'sky_transfer_v1', ('depth', 'source', 'grid', 'moving', 'cues', 'vectors'),
            ('sky_transfer_study', 'anchor_depth', 'anchor_depth_study', 'pixel_clock',
             'turn_study', 'grid_fit', 'stereo_stream'), run)
