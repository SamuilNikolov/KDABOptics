"""Evaluate report-specific association errors on the frozen retiming panel."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_jitter import ARMS, CUT, OFFSETS, count_choices, products, score, summarize
from .projection_retiming import RATE
from .report_projection import CASES
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE windows(id INTEGER REFERENCES views,clock TEXT,choices BLOB,matched BLOB,hits BLOB,
 at_zero BLOB,common_any BLOB,common_all BLOB,common_support BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
FIELDS = ('choices', 'matched', 'hits', 'at_zero', 'common_any', 'common_all', 'common_support')


def replay(prior, optical, radio, lens, i, passage, name):
    blobs = prior.execute('SELECT slots,delta,mask FROM comparisons WHERE id=? AND clock=?',
                          (i, name)).fetchone()
    n = DRAWS*3
    shape = len(OFFSETS), len(ARMS), n
    slots = unpack(blobs[0], (len(OFFSETS), n, 4), '<i2')
    rows, starts, choices, common = products(slots)
    points = np.full((480, 2), np.nan)
    for s, x, y in optical.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[s] = x, y
    _, kept, scenarios = packets(radio, passage, name)
    if np.any((slots >= 0) & ~kept.reshape(n, 4)):
        raise ValueError('frame assigned to a dropped report')
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    uv, inside = lens.project(reports)
    mask, delta = score(rows, choices, points, uv.reshape(len(ARMS), n, 4, 2),
                        inside.reshape(len(ARMS), n, 4), lens.f)
    # Recover all 13 paired calculations by indexing the larger response set.
    common_mask = mask[:, common].swapaxes(0, 1)
    common_delta = delta[:, common].swapaxes(0, 1)
    previous = unpack(blobs[1], (*shape, 2), '<f8')
    np.testing.assert_array_equal(common_mask, unpack(blobs[2], shape, 'u1'))
    np.testing.assert_allclose(common_delta, previous, rtol=0., atol=1.e-10)
    np.testing.assert_array_equal(np.linalg.norm(common_delta, axis=-1) >= CUT,
                                  np.linalg.norm(previous, axis=-1) >= CUT)
    return count_choices(mask, delta, starts, common)


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.source) as prior, read(a.original) as optical, read(a.clock) as radio:
        parent = inherit(db, prior, 'projection_retiming_v1',
                         dict(arms=ARMS, offsets=OFFSETS, ticks_per_s=RATE, cut=CUT,
                              fields=FIELDS, shape=[len(ARMS), DRAWS, 3], dtype='u1'),
                         ('clock', 'projection_retiming', 'projection_anchors', 'report_projection',
                          'report_projection_study', 'pixel_clock', 'turn_study'))
        settings = parent['settings']
        if (parent['hashes']['source'] != meta(db)['hashes']['original']
                or parent['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or settings['cut'] != CUT or settings['ticks_per_s'] != RATE
                or tuple(settings['offsets']) != OFFSETS
                or tuple(map(tuple, settings['arms'])) != ARMS):
            raise ValueError('incompatible retiming archive')
        for profile in ('guarded', 'bundled'):
            views = prior.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[4] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
            for clock in ('shared', 'late100'):
                records = []
                for i, g, cfg, _, sig in views:
                    stop()
                    camera, = optical.execute("""SELECT camera FROM views
                        WHERE id=? AND passage=? AND config=? AND profile=? AND signature=?""",
                        (i, g, cfg, profile, sig)).fetchone()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    data = replay(prior, optical, radio, lens, i, g, clock)
                    if data['choices'].max() > 255:
                        raise ValueError('choice count outside storage range')
                    db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?)',
                               (i, clock, *(pack(data[k], 'u1') for k in FIELDS)))
                    records.append(data)
                rows.extend(summarize(profile, clock, groups, records))
                db.commit()
                print('Verified', profile, clock, flush=True)
        if len(rows) != 20 or db.execute('SELECT count(*) FROM windows').fetchone()[0] != 220:
            raise ValueError('incomplete comparison')


if __name__ == '__main__':
    execute(__doc__, 'projection_jitter_v1', ('source', 'original', 'clock'),
            ('projection_jitter', 'projection_jitter_study', 'projection_retiming',
             'projection_anchors', 'report_projection', 'report_projection_study',
             'pixel_clock', 'turn_study'), run)
