"""Bound the effect of translation and exposure choice on measured image-plane checks."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS
from .projection_alignment import ARMS, BUDGETS, CUT, contrasts, extremes, summarize
from .projection_jitter import count_choices, products, score
from .projection_jitter_study import FIELDS as PRIOR
from .projection_retiming import OFFSETS, ZERO
from .report_projection import CASES
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT);
CREATE TABLE margins(id INTEGER REFERENCES views,clock TEXT,total BLOB,matched BLOB,base BLOB,
 low BLOB,high BLOB,low_slots BLOB,high_slots BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
TYPES = dict(total='u1', matched='u1', base='<f8', low='<f8', high='<f8',
             low_slots='<i2', high_slots='<i2')


def replay(previous, timing, optical, radio, lens, i, passage, name):
    n = DRAWS*3
    points = np.full((480, 2), np.nan)
    for s, x, y in optical.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[s] = x, y
    blob, = timing.execute('SELECT slots FROM comparisons WHERE id=? AND clock=?', (i, name)).fetchone()
    slots = unpack(blob, (len(OFFSETS), n, 4), '<i2')
    rows, starts, choices, common = products(slots)
    _, kept, scenarios = packets(radio, passage, name)
    if np.any((choices >= 0) & ~kept.reshape(n, 4)[rows]):
        raise ValueError('matched a dropped report')
    uv, inside = lens.project(scenarios[[CASES.index(arm) for arm in ARMS]])
    mask, delta = score(rows, choices, points, uv.reshape(len(ARMS), n, 4, 2),
                        inside.reshape(len(ARMS), n, 4), lens.f)
    earlier = previous.execute('SELECT * FROM windows WHERE id=? AND clock=?', (i, name)).fetchone()
    prior = count_choices(mask, delta, starts, common)
    for key, raw in zip(PRIOR, earlier[2:], strict=True):
        np.testing.assert_array_equal(prior[key], unpack(raw, (len(ARMS), n), 'u1'))
    result = extremes(mask, delta, starts, choices, common[ZERO])
    if result['total'].max() > 255:
        raise ValueError('too many choices')
    flags = contrasts(result, 0.)
    np.testing.assert_array_equal(flags['joint'], prior['hits'] == prior['choices'])
    np.testing.assert_array_equal(flags['nominal'], prior['at_zero'])
    np.testing.assert_array_equal(result['matched'], prior['matched'])
    return result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as previous, read(a.retiming) as timing,
          read(a.original) as optical, read(a.clock) as radio):
        prior = inherit(db, previous, 'projection_jitter_v1',
                        dict(arms=ARMS, offsets=OFFSETS, cut=CUT, budgets=BUDGETS, types=TYPES,
                             shape=[len(ARMS), DRAWS, 3], units='1000 pixels / focal length',
                             missing_slot=-1, missing_witness=-2),
                        ('original', 'clock', 'projection_jitter', 'projection_jitter_study',
                         'projection_retiming', 'projection_anchors', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'turn_study'))
        if (prior['hashes']['source'] != meta(db)['hashes']['retiming']
                or meta(optical)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')
                or tuple(prior['settings']['fields']) != PRIOR):
            raise ValueError('incompatible prior studies')
        for profile in ('guarded', 'bundled'):
            views = previous.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if len(groups) != 55 or len(set(groups)) != 9 or len({v[4] for v in views}) != 55:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?)', views)
            for name in ('shared', 'late100'):
                records = []
                for i, g, cfg, _, sig in views:
                    stop()
                    camera, = optical.execute("""SELECT camera FROM views
                        WHERE id=? AND passage=? AND config=? AND profile=? AND signature=?""",
                        (i, g, cfg, profile, sig)).fetchone()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    data = replay(previous, timing, optical, radio, lens, i, g, name)
                    db.execute('INSERT INTO margins VALUES (?,?,?,?,?,?,?,?,?)',
                               (i, name, *(pack(data[k], t) for k, t in TYPES.items())))
                    records.append(data)
                rows.extend(summarize(profile, name, groups, records))
                db.commit()
                print('Checked', profile, name, flush=True)
        if len(rows) != 80 or db.execute('SELECT count(*) FROM margins').fetchone()[0] != 220:
            raise ValueError('incomplete alignment analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_alignment_v1', ('source', 'retiming', 'original', 'clock'),
            ('projection_alignment', 'projection_alignment_study', 'projection_jitter',
             'projection_jitter_study', 'projection_retiming', 'projection_anchors',
             'report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
