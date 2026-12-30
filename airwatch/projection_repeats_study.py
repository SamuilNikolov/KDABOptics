"""Repeat target errors and losses while holding reference clocks and camera measurements fixed."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, GRID, SEED, simulate
from .projection_encounter import code_blocks
from .projection_onset import decide, rolling
from .projection_repeats import ARMS, MEASURES, NAMES, REPEATS, counts, schedules, summarize
from .report_projection import CLOCKS, CUT, Lock, evaluate, inject, match
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE seeds(passage INTEGER,replicate INTEGER,seed INTEGER UNIQUE,PRIMARY KEY(passage,replicate));
CREATE TABLE outcomes(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,mask BLOB,code BLOB,
 rolling_mask BLOB,rolling_code BLOB,status BLOB,first_s BLOB,counts BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def generate(radio, vectors, passage, configs, signals, name):
    targets = []
    for c in sorted(configs):
        data = np.array(vectors.execute('SELECT t_s,e,north,up,ve,vn,vu FROM targets WHERE config=? ORDER BY tick',
                                        (c,)).fetchall())
        np.testing.assert_allclose(data[:, 0], GRID, rtol=0., atol=1e-8)
        targets.append(data[:, 1:])
        np.testing.assert_allclose(targets[-1], targets[0], rtol=0., atol=1e-8)
    scenario, arm = CLOCKS[name]
    values, course = simulate(targets[-1], signals, EXTRA[scenario])
    xyz, unit, age = radio.execute("""SELECT reported,unit,age_s FROM packets JOIN clocks USING(passage,scenario)
                                   WHERE passage=? AND scenario=? AND arm=?""", (passage, scenario, arm)).fetchone()
    for x, blob in [(values, xyz), (course, unit)]:
        np.testing.assert_array_equal(x[:DRAWS], unpack(blob, x[:DRAWS].shape, '<f8'))
    fixed = unpack(age, (DRAWS, 12), '<f8')
    reports = inject(values[..., :3], course, ARMS)
    return reports, np.tile(fixed, (REPEATS+1, 1))


def visit(db, original, prior, row, name, reports, correction, kept):
    i, passage, config, seed, sky, camera, *state = row
    lock = Lock(*state)
    lens = lens_from_record(json.loads(camera), 0, True)
    data = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    slots = np.array([s for s, _, _ in data], int)
    points = np.array([(x, y) for _, x, y in data], float).reshape(-1, 2)
    choice, reason = match(lock, slots, correction, kept)
    active = choice >= 0
    selected = np.full(choice.shape, -1, int)
    xy = np.full((*active.shape, 2), np.nan)
    selected[active] = slots[choice[active]]
    xy[active] = points[choice[active]]
    a, b = original.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?', (i, name)).fetchone()
    np.testing.assert_array_equal(selected[:DRAWS], unpack(a, (DRAWS, 12), '<i2'))
    np.testing.assert_array_equal(reason[:DRAWS], unpack(b, (DRAWS, 12), 'u1'))
    delta, mask = evaluate(lens, reports, xy, reason)[:2]
    code = np.stack([code_blocks(x, y) for x, y in zip(mask, delta, strict=True)])
    changed = reports.copy()
    changed[:, :, :4] = reports[0, :, :4]
    scores, rolling_mask, _ = rolling(lens, changed, xy, reason)
    status, first, last = decide(scores, rolling_mask, CUT)
    rolling_code = np.where(np.isfinite(scores), 1+(scores >= CUT), 0).astype('u1')
    for j, (axis, m) in enumerate(ARMS):
        key = i, name, axis, m
        x, y = original.execute('SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                                key).fetchone()
        np.testing.assert_array_equal(delta[j, :DRAWS], unpack(x, (DRAWS, 3, 2), '<f8'))
        np.testing.assert_array_equal(mask[j, :DRAWS], unpack(y, (DRAWS, 3), 'u1'))
        v = prior.execute("""SELECT score,mask,status,first_s,last_s FROM exposures JOIN decisions
                          USING(id,clock,shape,axis,shift) WHERE id=? AND clock=? AND axis=? AND shift=?
                          AND rule='fixed' AND shape IN ('step','control')""", key).fetchone()
        for value, blob, dtype in zip((scores, rolling_mask, status, first, last), v,
                                      ('<f8', 'u1', 'u1', 'u1', 'u1'), strict=True):
            actual = value[j, :DRAWS]
            np.testing.assert_array_equal(actual, unpack(blob, actual.shape, dtype))
    result = counts(code, mask, status, first)
    db.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?,?,?)',
               (i, name, pack(selected, '<i2'), *(pack(x, 'u1') for x in
                (reason, mask, code, rolling_mask, rolling_code, status, first)), pack(result, '<i2')))
    return result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.projection) as original, read(a.source) as radio, read(a.vectors) as vectors, read(a.onset) as prior:
        parent = inherit(db, prior, 'projection_onset_v1',
                         dict(arms=ARMS, clocks=NAMES, repeats=REPEATS, original_index=0, draws=DRAWS,
                              cut=CUT, endpoints=MEASURES, numpy=np.__version__),
                         ('source', 'projection', 'projection_onset', 'report_projection', 'pixel_clock', 'turn_study'))
        if (parent['settings']['cut'] != CUT or DRAWS != 96 or SEED != 496901
                or meta(radio)['hashes']['vectors'] != meta(db)['hashes']['vectors']
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible panel')
        records = {name: [] for name in NAMES}
        groups = []
        for passage in range(1, 10):
            stop()
            views = original.execute("""SELECT id,passage,config,seed,sky,camera,track,status,top,second
                                    FROM views WHERE passage=? AND profile='guarded' ORDER BY id""",
                                    (passage,)).fetchall()
            seeds, signals = schedules(passage)
            db.executemany('INSERT INTO seeds VALUES (?,?,?)', [(passage, j, s) for j, s in enumerate(seeds)])
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', (v[:5] for v in views))
            groups.extend([passage]*len(views))
            for name in NAMES:
                reports, age = generate(radio, vectors, passage, {x[2] for x in views}, signals, name)
                for row in views:
                    stop()
                    records[name].append(visit(db, original, prior, row, name, reports, age, signals.retained))
                db.commit()
            print('Checked passage', passage, flush=True)
        rows.extend(summarize(np.array([records[name] for name in NAMES]), np.array(groups)))
        if len(rows) != 225 or db.execute('SELECT count(*) FROM outcomes').fetchone() != (110,):
            raise ValueError('incomplete panel')


if __name__ == '__main__':
    execute(__doc__, 'projection_repeats_v1', ('projection', 'source', 'vectors', 'onset'),
            ('projection_repeats', 'projection_repeats_study', 'projection_encounter', 'projection_anchors',
             'projection_onset', 'report_projection', 'pixel_clock', 'turn_study'), run)
