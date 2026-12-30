"""Reproject each initially tied track on all its own eligible exposures."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .projection_encounter import code_blocks
from .projection_selection import ARMS, METRICS, outcomes
from .projection_selection_support import BATCH, FIELDS, counts, summarize
from .projection_wait import LOCK, Lock, score
from .report_projection import CASES, CUT, evaluate
from .report_projection_study import packets
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack


DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,config TEXT,profile TEXT,signature TEXT,
 seed TEXT,sky TEXT,initial TEXT,winner INTEGER,age BLOB,kept BLOB,common_mask BLOB);
CREATE TABLE candidates(id INTEGER REFERENCES views,track INTEGER,ordinal INTEGER,
 slots BLOB,reason BLOB,delta BLOB,mask BLOB,codes BLOB,totals BLOB,
 PRIMARY KEY(id,track), UNIQUE(id,ordinal)) WITHOUT ROWID;
CREATE TABLE representatives(endpoint TEXT PRIMARY KEY,ordinals BLOB);
"""


def check(value, blob, dtype):
    np.testing.assert_array_equal(value, unpack(blob, value.shape, dtype))


def visit(db, parent, original, radio, motion, selected, row):
    i, passage, *_, initial, winner, shared_slots, why, mask, _ = row
    if row != selected.execute('SELECT * FROM views WHERE id=?', (i,)).fetchone():
        raise ValueError('common panel changed')
    cam, target, top, second = original.execute(
        'SELECT camera,track,top,second FROM views WHERE id=?', (i,)).fetchone()
    lens = lens_from_record(json.loads(cam), 0, True)
    shared = unpack(mask, (96, 3), 'u1')
    age, retained, scenarios = packets(radio, passage, 'shared')
    reports = scenarios[[CASES.index(arm) for arm in ARMS]]
    common_s = unpack(shared_slots, age.shape, '<i2')
    common_r = unpack(why, age.shape, 'u1')
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
               (*row[:9], pack(age, '<f8'), pack(retained, 'u1'), mask))
    candidates = parent.execute('SELECT * FROM candidates WHERE id=? ORDER BY track', (i,)).fetchall()
    tracks = [c[1] for c in candidates]
    if (winner not in tracks or (initial == 'used' and tracks != [target])
            or (initial == 'ambiguous' and (target is not None or len(tracks) < 2))):
        raise ValueError('invalid candidate set')
    results = []
    for j, (_, track, slots, reason, previous, prior_calls) in enumerate(candidates):
        obs = {s: (x, y, w) for s, x, y, w in parent.execute(
            'SELECT slot,ax,ay,width FROM observations WHERE id=? AND track=? ORDER BY slot', (i, track))}
        lock = Lock(track, 'used', top, second)
        values = score(lens, reports, lock, LOCK, obs, age, retained)
        s, r, delta, membership, calls = values
        check(s, slots, '<i2')
        check(r, reason, 'u1')
        if np.any((common_s >= 0) & (s != common_s)):
            raise ValueError('common exposure not available')
        points = np.full((480, 2), np.nan)
        for t, (x, y, _) in obs.items():
            points[t] = x, y
        vec, expected = evaluate(lens, reports, points[s], common_r)[:2]
        check(vec, previous, '<f8')
        if np.any(expected != shared):
            raise ValueError('common reports changed')
        before = np.stack([code_blocks(shared, v) for v in vec])
        check(before, prior_calls, 'u1')
        order, old = selected.execute(
            'SELECT ordinal,events FROM candidates WHERE id=? AND track=?', (i, track)).fetchone()
        check(outcomes(before[None])[1][0], old, 'i1')
        if j != order:
            raise ValueError('candidate order changed')
        if track == winner:
            earlier = motion.execute("""SELECT track,slots,reason,delta,mask,codes FROM views
                                       WHERE rule='margin' AND id=?""", (i,)).fetchone()
            if earlier[0] != winner:
                raise ValueError('changed motion choice')
            for x, b, fmt in zip(values, earlier[1:], ('<i2', 'u1', '<f8', 'u1', 'u1'), strict=True):
                check(x, b, fmt)
        if track == target:
            for k, (axis, m) in enumerate(ARMS):
                v, b = original.execute("""SELECT delta,pairs FROM trials WHERE id=?
                     AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                check(delta[k], v, '<f8')
                check(membership, b, 'u1')
        total = counts(calls, membership, before, shared)
        results.append(total)
        db.execute('INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?)',
                   (i, track, j, slots, reason, pack(delta, '<f8'), pack(membership, 'u1'),
                    pack(calls, 'u1'), pack(total, '<i2')))
    return passage, np.stack(results), tracks.index(winner), int((before[0] != 0).sum())


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.parent) as parent, read(a.source) as original, read(a.clock) as radio,
          read(a.motion) as motion, read(a.selected) as selected):
        settings = dict(arms=ARMS, clock='shared', metrics=METRICS, fields=FIELDS, batch=BATCH,
                        numpy=np.__version__, cut=CUT, indices='ordinal by increasing recording id',
                        layout='signed scaled residuals by arm, draw, window, coordinate. Age in seconds. '
                               'low and high without field prefix denote joint rates.')
        prior = inherit(db, parent, 'projection_set_v1', settings,
                        ('motion', 'source', 'clock', 'projection_set', 'projection_set_study',
                         'projection_wait', 'projection_anchors', 'projection_encounter', 'report_projection',
                         'report_projection_study', 'pixel_clock', 'turn_study'))
        other, own = meta(selected), meta(db)['hashes']
        if (other['study'] != 'projection_selection_v1' or other['hashes']['source'] != own['parent']
                or other['hashes']['projection_selection'] != own['projection_selection']
                or prior['settings']['arms'] != list(map(list, ARMS)) or prior['settings']['cut'] != CUT
                or prior['settings']['clock'] != 'shared' or prior['settings']['frames'] != LOCK
                or meta(original)['parent']['grid']['parent']['hashes']['optics']
                != digest(Path(__file__).parents[1]/'optics.py')):
            raise ValueError('incompatible candidate archives')
        sample = []
        for view in parent.execute("SELECT * FROM views WHERE profile='guarded' ORDER BY id"):
            stop()
            sample.append(visit(db, parent, original, radio, motion, selected, view))
        groups, records, choice, eligible = zip(*sample, strict=True)
        if len(groups) != 55 or len(set(groups)) != 9 or sum(eligible) != 14592:
            raise ValueError('incomplete panel')
        data, picks = summarize(groups, records, choice, sum(eligible), stop)
        if data[1]['choices'] != 110592:
            raise ValueError('changed assignment count')
        db.executemany('INSERT INTO representatives VALUES (?,?)',
                       [(name, pack(v, 'u1')) for name, v in picks.items()])
        rows.extend(data)


if __name__ == '__main__':
    execute(__doc__, 'projection_selection_support_v1', ('parent', 'source', 'clock', 'motion', 'selected'),
            ('projection_selection_support', 'projection_selection_support_study', 'projection_selection',
             'projection_set', 'projection_set_study', 'projection_wait', 'projection_anchors',
             'projection_encounter', 'report_projection', 'report_projection_study', 'pixel_clock',
             'turn_study'), run)
