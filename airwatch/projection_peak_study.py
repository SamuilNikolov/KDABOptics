"""Calibrate once, then score repeated encounter maxima on the original camera tracks."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_peak import FIELDS, RULES, SHAPE, decide, fit, summarize
from .projection_repeats import ARMS, NAMES, REPEATS, schedules
from .projection_repeats_study import generate
from .report_projection import CUT, evaluate
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,seed TEXT,sky TEXT);
CREATE TABLE fits(rule TEXT,omitted INTEGER,recordings TEXT,info TEXT,PRIMARY KEY(rule,omitted)) WITHOUT ROWID;
CREATE TABLE results(id INTEGER REFERENCES views,clock TEXT,maximum BLOB,code BLOB,data BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def calibrate(db, original):
    rows = original.execute("""SELECT id,passage,delta FROM views JOIN trials USING(id)
                             WHERE profile='guarded' AND clock='shared' AND axis='control' AND shift=0
                             ORDER BY id""").fetchall()
    base = np.stack([np.linalg.norm(unpack(v, (96, 3, 2), '<f8'), axis=-1) for _, _, v in rows])
    groups = np.array([g for _, g, _ in rows])
    if len(base) != 55 or set(groups) != set(range(1, 10)):
        raise ValueError('incomplete calibration data')
    fits = fit(base, groups)
    for (rule, omitted), info in fits.items():
        ids = [i for i, g, _ in rows if g != omitted]
        db.execute('INSERT INTO fits VALUES (?,?,?,?)', (rule, omitted, json.dumps(ids), json.dumps(info)))
    return fits


def visit(db, parent, check, original, row, name, reports, fitted):
    i, passage, _, _, _, camera = row
    lens = lens_from_record(json.loads(camera), 0, True)
    inputs = parent.execute('SELECT slots,reason,mask,code FROM outcomes WHERE id=? AND clock=?', (i, name)).fetchone()
    slots = unpack(inputs[0], (65*96, 12), '<i2')
    reason = unpack(inputs[1], slots.shape, 'u1')
    points = np.full((480, 2), np.nan)
    for slot, x, y in original.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[slot] = (x, y)
    if not np.array_equal(slots >= 0, reason == 0) or (slots >= len(points)).any():
        raise ValueError('incorrect exposure selection')
    xy = np.where((slots >= 0)[..., None], points[slots], np.nan)
    residual, mask = evaluate(lens, reports, xy, reason)[:2]
    score = np.linalg.norm(residual, axis=-1).reshape(SHAPE)
    np.testing.assert_array_equal(mask.reshape(SHAPE), unpack(inputs[2], SHAPE, 'u1'))
    fixed = np.where(np.isfinite(score), 1+(score >= CUT), 0)
    np.testing.assert_array_equal(fixed, unpack(inputs[3], SHAPE, 'u1'))
    limits = np.array([fitted[rule, passage if rule == 'other_passages' else 0]['boundary'] for rule in RULES])
    maximum, code, data = decide(score, mask.reshape(SHAPE), limits)
    edge, raw = check.execute('SELECT common,code FROM results WHERE id=? AND clock=?', (i, name)).fetchone()
    if edge != limits[0]:
        raise ValueError('window cutoff mismatch')
    np.testing.assert_array_equal(code[0], unpack(raw, (3, *SHAPE), 'u1')[1])
    if name == 'shared':
        for k, (axis, displacement) in enumerate(ARMS):
            v, = original.execute('SELECT delta FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                                  (i, name, axis, displacement)).fetchone()
            np.testing.assert_array_equal(score[k, 0], np.linalg.norm(unpack(v, (96, 3, 2), '<f8'), axis=-1))
    db.execute('INSERT INTO results VALUES (?,?,?,?,?)',
               (i, name, pack(maximum, '<f8'), pack(code, 'u1'), pack(data, 'u1')))
    return data


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.repeats) as parent, read(a.check) as check, read(a.projection) as original,
          read(a.source) as radio, read(a.vectors) as vectors):
        prev = inherit(db, check, 'projection_common_transfer_v1',
                       dict(shape=[len(RULES), *SHAPE[:-1], len(FIELDS)], fields=FIELDS, rules=RULES,
                            arms=ARMS, repeats=REPEATS, clocks=NAMES, numpy=np.__version__, dtype='u1'),
                       ('projection', 'source', 'vectors', 'pixel_clock', 'projection_repeats', 'repeats',
                        'projection_repeats_study', 'report_projection', 'turn_study', 'projection_common_threshold',
                        'projection_common_transfer', 'projection_common_transfer_study'))
        if (prev['settings']['rules'][1] != 'original' or SHAPE != (3, 65, 96, 3)
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible inputs')
        fitted = calibrate(db, original)
        records = {name: [] for name in NAMES}
        groups = []
        for passage in range(1, 10):
            stop()
            views = original.execute("""SELECT id,passage,config,seed,sky,camera FROM views
                                     WHERE passage=? AND profile='guarded' ORDER BY id""", (passage,)).fetchall()
            seeds, signals = schedules(passage)
            if ([(j, s) for j, s in enumerate(seeds)] != parent.execute(
                    'SELECT replicate,seed FROM seeds WHERE passage=? ORDER BY replicate', (passage,)).fetchall()
                    or [v[:5] for v in views] != parent.execute(
                    'SELECT * FROM views WHERE passage=? ORDER BY id', (passage,)).fetchall()):
                raise ValueError('inconsistent schedules')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', (v[:5] for v in views))
            groups.extend([passage]*len(views))
            for name in NAMES:
                reports, _ = generate(radio, vectors, passage, {x[2] for x in views}, signals, name)
                for row in views:
                    stop()
                    records[name].append(visit(db, parent, check, original, row, name, reports, fitted))
                db.commit()
            print('Checked passage', passage, flush=True)
        rows.extend(summarize(np.array([records[name] for name in NAMES]), np.array(groups), fitted))


if __name__ == '__main__':
    execute(__doc__, 'projection_peak_v1', ('repeats', 'check', 'projection', 'source', 'vectors'),
            ('projection_peak', 'projection_peak_study', 'projection_common_encounter', 'projection_common_transfer',
             'projection_common_transfer_study', 'projection_common_threshold',
             'projection_common_threshold_study', 'projection_repeats',
             'projection_repeats_study', 'report_projection', 'pixel_clock', 'turn_study'), run)
