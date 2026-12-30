"""Paired exposure and translation sensitivity of three calibrated rules and the fixed norm."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_alignment import contrasts
from .projection_alignment_study import TYPES
from .projection_jitter import products
from .projection_retiming import OFFSETS, ZERO
from .projection_weight_margin import (ARMS, BITS, CASES, CUT, HEIGHTS, LABELS, MISSING, MODES,
                                       RADIUS, RULES, TIMING, WEIGHT, classify, reduce_choices, summarize)
from .report_projection import CASES as HORIZONTAL
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,seed TEXT);
CREATE TABLE margins(id INTEGER REFERENCES views,clock TEXT,starts BLOB,nominal BLOB,mask BLOB,codes BLOB,
 PRIMARY KEY(id,clock)) WITHOUT ROWID;
"""
SOURCES = ('retiming', 'original', 'clock', 'projection_alignment', 'projection_alignment_study',
           'projection_jitter', 'projection_retiming', 'projection_anchors', 'report_projection',
           'report_projection_study', 'pixel_clock', 'turn_study')


def replay(optical, timing, radio, lens, i, passage, name):
    f = len(CASES)
    points = np.full((480, 2), np.nan)
    for s, x, y in optical.execute('SELECT slot,ax,ay FROM observations WHERE id=?', (i,)):
        points[s] = x, y
    blob, = timing.execute('SELECT slots FROM comparisons WHERE id=? AND clock=?', (i, name)).fetchone()
    slots = unpack(blob, (len(OFFSETS), 288, 4), '<i2')
    rows, starts, choices, common = products(slots)
    _, kept, scenarios = packets(radio, passage, name)
    if np.any((choices >= 0) & ~kept.reshape(288, 4)[rows]):
        raise ValueError('dropped report used')
    visible = choices >= 0
    anchors = points[choices]
    if not np.isfinite(anchors[visible]).all():
        raise ValueError('missing optical point')
    reports = scenarios[[HORIZONTAL.index(ARMS[k]) for h, k in CASES]]
    reports[..., 2] += np.array([HEIGHTS[h] for h, k in CASES])[:, None, None]
    uv, inside = lens.project(reports)
    valid = inside.reshape(f, 288, 4)[:, rows] & visible
    mask = (valid @ np.array([1, 2, 4, 8])).astype('u1')
    residual = uv.reshape(f, 288, 4, 2)[:, rows]-anchors[None]
    n = BITS[mask]
    delta = np.where(valid[..., None], residual, 0.).sum(axis=2)/np.maximum(n[..., None], 1)*1000./lens.f
    delta[n < 2] = np.nan
    return mask, delta, starts, common[ZERO]


def check_prior(align, weight, i, name, mask, codes, nominal, result):
    m, c = weight.execute('SELECT mask,calls FROM decisions WHERE id=? AND clock=?', (i, name)).fetchone()
    previous = unpack(c, (len(LABELS), len(CASES), 288), 'u1')
    np.testing.assert_array_equal(mask[:, nominal], unpack(m, (len(CASES), 288), 'u1'))
    current = codes[1:, :, nominal]
    np.testing.assert_array_equal(np.where(current == MISSING, MISSING, current & 1), previous)
    parts = align.execute('SELECT * FROM margins WHERE id=? AND clock=?', (i, name)).fetchone()[2:]
    base = {k: unpack(b, (len(ARMS), 288), TYPES[k])
            for k, b in zip(TYPES, parts, strict=True) if not k.endswith('_slots')}
    fixed = contrasts(base, RADIUS)
    for mode, key in enumerate(('nominal', 'timing_only', 'translation_only', 'joint')):
        np.testing.assert_array_equal(result['response'][mode, 0, :len(ARMS)], fixed[key])


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.alignment) as align, read(a.weight) as weight, read(a.retiming) as timing,
          read(a.original) as optical, read(a.clock) as radio):
        prior = inherit(db, align, 'projection_alignment_v1',
                        dict(arms=ARMS, offsets=OFFSETS, heights_m=HEIGHTS, cases=CASES,
                             weight=WEIGHT, rules=RULES, modes=MODES, cut=CUT, radius=RADIUS,
                             codes=dict(quiet=0, warning=1, always=3, never=4, missing=MISSING),
                             shape=[len(RULES), len(CASES), 'selections'], numpy=np.__version__), SOURCES)
        old = meta(weight)
        own = meta(db)['hashes']
        if (old['study'] != 'projection_weight_v1' or old['settings']['weight'] != WEIGHT
                or old['settings']['cases'] != list(map(list, CASES))
                or old['parent']['hashes']['original'] != own['original']
                or old['hashes']['projection_weight'] != own['projection_weight']
                or prior['settings']['cut'] != CUT or list(OFFSETS) != prior['settings']['offsets']
                or meta(optical)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible parents')
        total = 0
        for profile in ('guarded', 'bundled'):
            views = weight.execute('SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = np.array([v[1] for v in views])
            seeds = np.array([v[5] for v in views])
            if len(views) != 55 or len(set(groups)) != 9 or len(set(seeds)) != 5:
                raise ValueError('incomplete panel')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', views)
            for name in TIMING:
                records = []
                for i, g, cfg, _, sig, seed in views:
                    stop()
                    camera, = optical.execute("""SELECT camera FROM views
                        WHERE id=? AND passage=? AND config=? AND profile=? AND signature=? AND seed=?""",
                        (i, g, cfg, profile, sig, seed)).fetchone()
                    lens = lens_from_record(json.loads(camera), 0, True)
                    lookup = dict(weight.execute('SELECT rule,cut FROM folds WHERE profile=? AND seed=?',
                                                 (profile, seed)))
                    cuts = np.array([CUT, *(lookup[k] for k in LABELS)])
                    m, d, starts, nominal = replay(optical, timing, radio, lens, i, g, name)
                    codes = classify(d, m, cuts)
                    result = reduce_choices(m, codes, starts, nominal)
                    check_prior(align, weight, i, name, m, codes, nominal, result)
                    db.execute('INSERT INTO margins VALUES (?,?,?,?,?,?)',
                               (i, name, pack(starts, '<i4'), pack(nominal, '<i4'), pack(m, 'u1'), pack(codes, 'u1')))
                    records.append(result)
                    total += m.shape[1]
                rows.extend(summarize(profile, name, records, groups, seeds))
                db.commit()
                print('Compared', profile, name, total, flush=True)
        if (len(rows) != 448 or total != 1340438
                or db.execute('SELECT count(*) FROM margins').fetchone()[0] != 220):
            raise ValueError('incomplete margin replay')


if __name__ == '__main__':
    execute(__doc__, 'projection_weight_margin_v1', ('alignment', 'weight', 'retiming', 'original', 'clock'),
            ('projection_weight_margin', 'projection_weight_margin_study', 'projection_weight', *SOURCES[3:]), run)
