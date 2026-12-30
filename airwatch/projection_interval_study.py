"""Replay a common offset interval including possible extra age, without selecting a best match."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_interval import ARMS, CUT, OFFSETS, RATE, WIDE, codes, indices, summarize
from .report_projection import CASES, Lock, evaluate, match
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE comparisons(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,
 delta BLOB,mask BLOB,codes BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, original, radio, prior, row, clock):
    i, passage, config, profile, sig, seed, sky, camera, *state = row
    if prior.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone() != row[:5]:
        raise ValueError('different view')
    lens = lens_from_record(json.loads(camera), 0, True)
    lock = Lock(*state)
    data = original.execute('SELECT slot,ax,ay FROM observations WHERE id=? ORDER BY slot', (i,)).fetchall()
    slots = np.array([s for s, _, _ in data], int)
    points = np.array([(x, y) for _, x, y in data], float).reshape(-1, 2)
    if (lock.track is None and len(slots)) or not np.isfinite(points).all():
        raise ValueError('incompatible optical measurements')
    age, kept, scenarios = packets(radio, passage, clock)
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    selected = indices(slots, age, kept)
    times = np.full(selected.shape, -1, int)
    used = selected >= 0
    times[used] = slots[selected[used]]
    reasons, deltas, masks = [], [], []
    for tick, choice in zip(WIDE, selected, strict=True):
        check, reason = match(lock, slots, age-tick/RATE, kept)
        np.testing.assert_array_equal(check, choice)
        active = choice >= 0
        xy = np.full((*active.shape, 2), np.nan)
        xy[active] = points[choice[active]]
        d, m = evaluate(lens, reports, xy, reason)[:2]
        reasons.append(reason)
        deltas.append(d)
        masks.append(m)
    reasons, delta, mask = map(np.stack, (reasons, deltas, masks))
    calls = codes(delta, mask)
    take = [WIDE.index(x) for x in OFFSETS]
    archive = prior.execute('SELECT slots,reason,delta,mask FROM comparisons WHERE id=? AND clock=?',
                            (i, clock)).fetchone()
    arrays = (times, reasons, delta, mask)
    types = ('<i2', 'u1', '<f8', 'u1')
    for block, dtype, blob in zip(arrays, types, archive, strict=True):
        np.testing.assert_array_equal(block[take], unpack(blob, block[take].shape, dtype))
    db.execute('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?)',
               (i, clock, *(pack(v, dt) for v, dt in zip(arrays, types)), pack(calls, 'u1')))
    return calls, mask


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.source) as prior:
        parent = inherit(db, prior, 'projection_retiming_v1',
                         dict(arms=ARMS, offsets=WIDE, ticks_per_s=RATE, cut=CUT, reference=OFFSETS,
                              interpretation='positive shifts camera query later', numpy=np.__version__),
                         ('clock', 'projection_retiming', 'projection_retiming_study', 'projection_anchors',
                          'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (parent['hashes']['source'] != meta(db)['hashes']['original']
                or parent['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or parent['settings']['offsets'] != list(OFFSETS)
                or parent['settings']['arms'] != list(map(list, ARMS)) or parent['settings']['cut'] != CUT
                or parent['parent']['settings']['draws'] != DRAWS):
            raise ValueError('different archive, lens or timing schedule')
        for profile in ('guarded', 'bundled'):
            views = original.execute("""SELECT id,passage,config,profile,signature,seed,sky,camera,
                                     track,status,top,second FROM views WHERE profile=? ORDER BY id""",
                                     (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', (v[:7] for v in views))
            for clock in ('shared', 'late100'):
                records = []
                for item in views:
                    stop()
                    records.append(visit(db, original, radio, prior, item, clock))
                stop()
                calls, masks = map(np.stack, zip(*records))
                rows.extend(summarize(profile, clock, calls, masks, groups, seeds))
                db.commit()
                print('Checked', profile, clock, flush=True)
        if len(rows) != 80 or db.execute('SELECT count(*) FROM comparisons').fetchone() != (220,):
            raise ValueError('missing rows')


if __name__ == '__main__':
    execute(__doc__, 'projection_interval_v1', ('source', 'clock', 'original'),
            ('projection_interval', 'projection_interval_study', 'projection_retiming', 'projection_retiming_study',
             'projection_terms', 'projection_anchors', 'report_projection', 'report_projection_study',
             'pixel_clock', 'turn_study'), run)
