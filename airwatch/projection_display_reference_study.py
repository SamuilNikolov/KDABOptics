"""Substitute projected reference points on the same display warning windows."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_anchors import ARMS, SHAPE, images
from .projection_bearing import estimate, horizontal
from .projection_display_reference import summarize
from .projection_encounter import code_blocks
from .report_projection import CASES, CLOCKS, CUT, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,sky TEXT,profile TEXT,signature TEXT);
CREATE TABLE windows(id INTEGER REFERENCES views,clock TEXT,axis TEXT,shift INTEGER,mask BLOB,flagged BLOB,
 measured_code BLOB,reference_code BLOB,measured_m BLOB,reference_m BLOB,
 PRIMARY KEY(id,clock,axis,shift)) WITHOUT ROWID;
"""
SOURCES = ('projection_anchors', 'projection_anchors_study', 'report_projection', 'report_projection_study',
           'pixel_clock', 'turn_study', 'vectors', 'clock')
TYPES = ('u1', 'u1', 'u1', 'u1', '<f8', '<f8')


def visit(db, src, anchors, display, radio, vectors, view, name):
    i, passage, config, sky, profile, signature, camera = view
    key = i, name
    lens = lens_from_record(json.loads(camera), 0, True)
    slots, reasons, audit, xy, uv = anchors.execute(
        'SELECT slots,reason,audit,measured,reference FROM exposures WHERE id=? AND clock=?', key).fetchone()
    observations = {s: (x, y, w) for s, x, y, w in src.execute(
        'SELECT slot,ax,ay,width FROM observations WHERE id=?', (i,))}
    trajectory = np.array(vectors.execute('SELECT e,north,up FROM targets WHERE config=? ORDER BY tick',
                                          (config,)).fetchall())
    reason = unpack(reasons, SHAPE, 'u1')
    a, b, flags = images(lens, unpack(slots, SHAPE, '<i2'), reason, observations, trajectory)
    for x, blob in [(a, xy), (b, uv)]:
        np.testing.assert_array_equal(x, unpack(blob, x.shape, '<f8'))
    np.testing.assert_array_equal(flags, unpack(audit, SHAPE, 'u1'))
    _, kept, reports = packets(radio, passage, name)
    np.testing.assert_array_equal(kept, reason != 1)
    reports = reports[[CASES.index(arm) for arm in ARMS]]
    size = SHAPE[0], 3, 4, 2
    arms = []
    for points in (a, b):
        delta, masks = evaluate(lens, reports, points, reason)[:2]
        directions = horizontal(lens, points).reshape(size)
        arms.append((directions, delta, masks))
    output = []
    for j, arm in enumerate(ARMS):
        where = (*key, *arm)
        m, f, measured, reference = anchors.execute(
            'SELECT mask,concern,measured,reference FROM decisions WHERE id=? AND clock=? AND axis=? AND shift=?',
            where).fetchone()
        old, code, signed, new = display.execute(
            'SELECT mask,code,signed_m,new_warning FROM windows WHERE id=? AND clock=? AND axis=? AND shift=?',
            where).fetchone()
        if m != old:
            raise ValueError('different packet masks')
        mask = unpack(m, size[:2], 'u1')
        far = unpack(f, size[:2], 'u1').astype(bool)
        used = (mask[..., None] & [1, 2, 4, 8]) > 0
        np.testing.assert_array_equal(far, (used.sum(-1) >= 2) & (used & (flags.reshape(used.shape) == 2)).any(-1))
        relative = (reports[j, ..., :2]-lens.eye[:2]).reshape(size)
        decisions, values = [], []
        for (directions, delta, masks), blob in zip(arms, (measured, reference), strict=True):
            np.testing.assert_array_equal(masks[j], mask)
            archived = unpack(blob, (*mask.shape, 2), '<f8')
            np.testing.assert_allclose(delta[j], archived, rtol=0., atol=1e-10)
            status = code_blocks(mask, delta[j])
            np.testing.assert_array_equal(status, code_blocks(mask, archived))
            decisions.append(status)
            values.append(estimate(directions, relative, mask)[2])
        np.testing.assert_array_equal(decisions[0], unpack(code, mask.shape, 'u1'))
        np.testing.assert_allclose(values[0], unpack(signed, mask.shape, '<f8'), rtol=0., atol=1e-10)
        fields = (mask, far, *decisions, *values)
        output.append(fields)
        gained = (mask == output[0][0]) & (output[0][2] == 1) & (decisions[0] == 2)
        np.testing.assert_array_equal(gained, unpack(new, mask.shape, 'u1'))
        db.execute('INSERT INTO windows VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (*where, *(pack(v, dt) for v, dt in zip(fields, TYPES, strict=True))))
    return output


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as src, read(a.anchors) as anchors, read(a.display) as display,
          read(a.clock) as radio, read(a.vectors) as vectors):
        prior = inherit(db, anchors, 'projection_anchors_v1',
                        dict(clocks=CLOCKS, cut=CUT, arms=ARMS, large_m=25., units='m', types=TYPES),
                        ('source', *SOURCES))
        parent, own = meta(display), meta(db)['hashes']
        if (parent['study'] != 'projection_display_v1' or parent['hashes']['projection'] != own['source']
                or parent['settings']['cut'] != CUT or prior['settings']['cut'] != CUT
                or any(parent['hashes'][k] != own[k] for k in
                       ('projection_display', 'projection_bearing', 'projection_encounter'))
                or prior['parent']['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('changed projection, bearing, lens or warning calculation')
        for profile in ('guarded', 'bundled'):
            views = src.execute('SELECT id,passage,config,sky,profile,signature,camera FROM views '
                                'WHERE profile=? ORDER BY id', (profile,)).fetchall()
            groups = [v[1] for v in views]
            if (len(views) != 55 or len(set(groups)) != 9 or [v[:-1] for v in views] != display.execute(
                    'SELECT * FROM views WHERE profile=? ORDER BY id', (profile,)).fetchall()):
                raise ValueError('inconsistent recording set')
            db.executemany('INSERT INTO views VALUES (?,?,?,?,?,?)', [v[:-1] for v in views])
            for name in CLOCKS:
                records = []
                for v in views:
                    stop()
                    records.append(visit(db, src, anchors, display, radio, vectors, v, name))
                for j, arm in enumerate(ARMS):
                    current = tuple(np.stack(x) for x in zip(*(record[j] for record in records), strict=True))
                    if j == 0:
                        base = current[0], current[2], current[3]
                    rows.extend(summarize(profile, name, arm, groups, current, base))
                db.commit()
        if len(rows) != 256 or db.execute('SELECT count(*) FROM windows').fetchone()[0] != 2200:
            raise ValueError('incomplete paired analysis')


if __name__ == '__main__':
    execute(__doc__, 'projection_display_reference_v1', ('source', 'anchors', 'display', 'clock', 'vectors'),
            ('projection_display_reference', 'projection_display_reference_study', 'projection_display',
             'projection_bearing', 'projection_encounter', *SOURCES[:-2]), run)
