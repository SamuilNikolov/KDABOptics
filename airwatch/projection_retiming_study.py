"""Replay common time offsets on frozen tracks, keeping every scheduled comparison."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_retiming import ARMS, OFFSETS, RATE, ZERO, integer_matches, summarize
from .report_projection import CASES, CUT, Lock, evaluate, match
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE comparisons(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,
 delta BLOB,mask BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def replay(src, radio, lens, i, passage, lock, name):
    observations = src.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot',
                               (i,)).fetchall()
    slots = np.array([s for s, _, _ in observations], int)
    points = np.array([(x, y) for _, x, y in observations], float).reshape(-1, 2)
    if (lock.track is None and len(slots)) or not np.isfinite(points).all():
        raise ValueError('inconsistent image track')
    age, kept, scenarios = packets(radio, passage, name)
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    indices = integer_matches(slots, age, kept)
    all_slots = np.full(indices.shape, -1, int)
    valid = indices >= 0
    all_slots[valid] = slots[indices[valid]]
    codes, deltas, masks = [], [], []
    for tick, choice in zip(OFFSETS, indices, strict=True):
        check, reason = match(lock, slots, age-tick/RATE, kept)
        np.testing.assert_array_equal(choice, check)
        active = choice >= 0
        points_at = np.full((*active.shape, 2), np.nan)
        points_at[active] = points[choice[active]]
        d, m = evaluate(lens, reports, points_at, reason)[:2]
        codes.append(reason)
        deltas.append(d)
        masks.append(m)
    original = src.execute('SELECT slots,reason FROM checks WHERE id=? AND clock=?',
                           (i, name)).fetchone()
    np.testing.assert_array_equal(all_slots[ZERO], unpack(original[0], age.shape, '<i2'))
    np.testing.assert_array_equal(codes[ZERO], unpack(original[1], age.shape, 'u1'))
    for k, (axis, m) in enumerate(ARMS):
        blobs = src.execute('SELECT delta,pairs FROM trials WHERE id=? AND clock=? AND axis=? AND shift=?',
                            (i, name, axis, m)).fetchone()
        delta = unpack(blobs[0], (DRAWS, 3, 2), '<f8')
        np.testing.assert_allclose(deltas[ZERO][k], delta, atol=1.e-10, rtol=0.)
        np.testing.assert_array_equal(np.linalg.norm(deltas[ZERO][k], axis=-1) >= CUT,
                                      np.linalg.norm(delta, axis=-1) >= CUT)
        np.testing.assert_array_equal(masks[ZERO][k], unpack(blobs[1], (DRAWS, 3), 'u1'))
    return all_slots, np.stack(codes), np.stack(deltas), np.stack(masks)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as src, read(a.clock) as radio:
        prior = inherit(db, src, 'report_projection_v1',
                        dict(arms=ARMS, offsets=OFFSETS, ticks_per_s=RATE, cut=CUT,
                             interpretation='positive shifts camera query later'),
                        ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['clock']
                or prior['parent']['grid']['parent']['hashes']['optics'] != digest(Path(__file__).parents[1]/'optics.py')
                or prior['settings']['cut'] != CUT or prior['settings']['draws'] != DRAWS):
            raise ValueError('incompatible implementation or radio inputs')
        for profile in ('guarded', 'bundled'):
            views = src.execute("""SELECT id,passage,config,signature,camera,track,status,top,second
                                 FROM views WHERE profile=? ORDER BY id""", (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[3] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)',
                           ((i, g, cfg, profile, sig) for i, g, cfg, sig, *_ in views))
            for clock in ('shared', 'late100'):
                records = []
                for i, g, _, _, camera, *lock in views:
                    stop()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    slots, codes, delta, mask = replay(src, radio, lens, i, g, Lock(*lock), clock)
                    db.execute('INSERT INTO comparisons VALUES (?,?,?,?,?,?)',
                               (i, clock, pack(slots, '<i2'), pack(codes, 'u1'),
                                pack(delta, '<f8'), pack(mask, 'u1')))
                    records.append((delta, mask))
                rows.extend(summarize(profile, clock, groups, records))
                db.commit()
                print('Checked', profile, clock, flush=True)
        if len(rows) != 20 or db.execute('SELECT count(*) FROM comparisons').fetchone()[0] != 220:
            raise ValueError('incomplete retiming panel')


if __name__ == '__main__':
    execute(__doc__, 'projection_retiming_v1', ('source', 'clock'),
            ('projection_retiming', 'projection_retiming_study', 'projection_anchors',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
