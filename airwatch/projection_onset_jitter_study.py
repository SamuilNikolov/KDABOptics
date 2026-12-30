"""Evaluate report-specific timing uncertainty across overlapping onset windows."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, EXTRA, RECEIPTS
from .projection_onset import ARMS, scenarios
from .projection_onset_jitter import (CASES, CUT, HORIZONS, OFFSETS, TAKE, WIDE, choices, common_paths,
                                      local, paths, summarize)
from .report_projection import CLOCKS
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT,sky TEXT);
CREATE TABLE comparisons(id INTEGER REFERENCES views,clock TEXT,levels BLOB,common_times BLOB,
 common_fail BLOB,varying_times BLOB,varying_fail BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""


def visit(db, original, radio, source, prior, row, name):
    i, passage = row[:2]
    if prior.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone() != row:
        raise ValueError('wrong recording')
    camera, = original.execute('SELECT camera FROM views WHERE id=?', (i,)).fetchone()
    lens = lens_from_record(json.loads(camera), 0, True)
    jitter = unpack(radio.execute('SELECT jitter_s FROM passages WHERE id=?', (passage,)).fetchone()[0],
                    (DRAWS, 12), '<f8')
    measured = RECEIPTS-.5-EXTRA[CLOCKS[name][0]]+jitter
    reports = scenarios(packets(radio, passage, name)[2], measured)[0][[ARMS.index(u) for u in CASES]]
    keys = i, name
    s, = source.execute('SELECT slots FROM comparisons WHERE id=? AND clock=?', keys).fetchone()
    slots = unpack(s, (len(WIDE), DRAWS, 12), '<i2')[list(TAKE)]
    levels, rank = choices(slots)
    np.testing.assert_array_equal(levels[np.arange(DRAWS)[:, None], np.arange(12), rank], slots)
    coords = np.full((480, 2), np.nan)
    for slot, x, y in original.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        coords[slot] = x, y
    valid, codes, masks, ranks = local(levels, rank, coords, *lens.project(reports), lens.f)
    m, c, status, first = prior.execute('SELECT mask,code,status,first_s FROM comparisons WHERE id=? AND clock=?',
                                        keys).fetchone()
    shape = len(CASES), len(WIDE), DRAWS
    for actual, blob in [(codes, c), (masks, m)]:
        expected = unpack(blob, (*shape, 9), 'u1')[:, TAKE]
        for j in range(9):
            chosen = actual[j][:, np.arange(DRAWS), ranks[j]]
            np.testing.assert_array_equal(expected[..., j], chosen)
    common = common_paths(*(unpack(v, shape, 'u1')[:, TAKE] for v in (status, first)))
    varying = paths(valid, codes, masks)
    db.execute('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?)',
               (*keys, pack(levels, '<i2'), *(pack(x, 'u1') for x in (*common, *varying))))
    return *common, *varying


def run(a, db, stop, rows):
    db.executescript(DDL)
    with read(a.original) as original, read(a.clock) as radio, read(a.source) as source, read(a.onset) as prior:
        parent = inherit(db, prior, 'projection_onset_interval_v1',
                         dict(arms=CASES, offsets=OFFSETS, cut=CUT, deadlines=HORIZONS,
                              interpretation='one exposure per report across all decisions', numpy=np.__version__),
                         ('clock', 'original', 'source', 'projection_onset_interval', 'projection_onset_interval_study',
                          'projection_onset', 'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'))
        if (parent['settings']['arms'] != list(map(list, CASES)) or parent['settings']['cut'] != CUT
                or parent['settings']['offsets'] != list(WIDE) or parent['settings']['deadlines'] != list(HORIZONS)
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('different clock, onset or lens')
        for profile in ('guarded', 'bundled'):
            views = source.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?,?)', views)
            for name in ('shared', 'late100'):
                records = []
                for item in views:
                    stop()
                    records.append(visit(db, original, radio, source, prior, item, name))
                stop()
                t, f, u, g = map(np.stack, zip(*records))
                rows.extend(summarize(profile, name, (t, f), (u, g), groups, seeds))
                db.commit()
                print('Checked', profile, name, flush=True)
        if len(rows) != 40 or db.execute('SELECT count(*) FROM comparisons').fetchone() != (220,):
            raise ValueError('incomplete replay')


if __name__ == '__main__':
    execute(__doc__, 'projection_onset_jitter_v1', ('source', 'clock', 'original', 'onset'),
            ('projection_onset_jitter', 'projection_onset_jitter_study', 'projection_interval',
             'projection_retiming', 'projection_anchors', 'projection_onset', 'projection_onset_interval',
             'projection_onset_interval_study', 'projection_terms', 'report_projection',
             'report_projection_study', 'pixel_clock', 'turn_study'), run)
