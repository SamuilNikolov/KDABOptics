"""Compare blind report screens over matched KDAB clock-transfer trials."""
from collections import Counter, defaultdict

import numpy as np

from .distinct_study import read
from .fit_consistency import RULES
from .pixel_clock import DRAWS, evaluate, optical, windows
from .pixel_clock_study import track
from .report_screen import (BITS, FIT_M, HEIGHT_M, POLICIES, SPEED_MPS, reasons, transitions)
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

PANELS = (('same', 'shared'), ('same', 'known'), ('late100', 'shared'),
          ('late500', 'shared'), ('late500', 'strict'))
DDL = """
CREATE TABLE screens(id INTEGER,scenario TEXT,arm TEXT,flags BLOB,
 PRIMARY KEY(id,scenario,arm)) WITHOUT ROWID;
"""


def replay(src, i, passage, case, arm, state, keep):
    dims = (DRAWS, 12)
    row = src.execute("""SELECT kept,reported,unit,age_s,code,residual,direction
        FROM measurements m JOIN clocks c USING(scenario,arm)
        JOIN packets USING(passage,scenario) JOIN passages p ON p.id=c.passage
        WHERE m.id=? AND c.passage=? AND scenario=? AND arm=?""", (i, passage, case, arm)).fetchone()
    kept, reports, units, times, codes, residual, direction = row
    age = unpack(times, dims, '<f8')
    image, code = optical(state, age, unpack(kept, dims, 'u1').astype(bool))
    if not np.array_equal(code, unpack(codes, dims, 'u1')):
        raise ValueError('support differs from parent')
    valid = code == 0
    delta = unpack(reports, (*dims, 4), '<f8') - image
    flags = reasons(age, keep, delta[..., 2:], valid)
    unit = unpack(units, (*dims, 2), '<f8')
    old = unpack(residual, (DRAWS*3, 4), '<f8')
    prior = unpack(direction, (DRAWS*3, 2), '<f8')
    baseline = evaluate(old, prior)
    scores = {}
    for name, bits in POLICIES.items():
        use = valid & ((flags & bits) == 0)
        x, y = windows(delta, use), windows(unit, use)
        if name == 'original':
            if not (np.array_equal(x, old, equal_nan=True) and np.array_equal(y, prior, equal_nan=True)):
                raise ValueError('different reference measurements')
        counts = transitions(baseline, evaluate(x, y))
        scores[name] = dict(reports=int(valid.sum()), withheld=int((valid & ~use).sum()), **counts)
    return flags, scores


def run(a, db, stop, rows):
    db.executescript(DDL)
    settings = dict(panels=PANELS, policies=POLICIES, reasons=BITS, rules=RULES,
                    fit_m=FIT_M, height_m=HEIGHT_M, speed_mps=SPEED_MPS)
    totals = defaultdict(Counter)
    support = defaultdict(set)
    with read(a.source) as src, read(a.grid) as grid:
        parent = inherit(db, src, 'pixel_clock_v1', settings,
                         ('grid', 'pixel_clock', 'pixel_clock_study', 'turn_study'))
        if parent['grid']['hashes']['fit_consistency'] != meta(db)['hashes']['fit_consistency']:
            raise ValueError('different fit quality definitions')
        query = """SELECT t.id,t.passage,p.aircraft,t.rig,t.model,t.sky FROM takes t
                 JOIN passages p ON t.passage=p.id ORDER BY t.id"""
        for i, passage, aircraft, rig, model, sky in src.execute(query):
            stop()
            state = track(grid, i)
            keep = np.array([r[0] for r in grid.execute(
                'SELECT keep FROM fits WHERE id=? ORDER BY tick', (i,))], int)
            groups = [('all', 'all', 'all'), (aircraft, passage, 'all')]
            if rig == 'moving':
                groups += [(aircraft, passage, sky)]
            for case, arm in PANELS:
                flags, scores = replay(src, i, passage, case, arm, state, keep)
                db.execute('INSERT INTO screens VALUES (?,?,?,?)', (i, case, arm, pack(flags, 'u1')))
                for name, counts in scores.items():
                    for group in groups:
                        key = (rig, model, *group, case, arm, name)
                        totals[key].update(counts)
                        support[key].add((i, passage))
    if db.execute('SELECT count(*) FROM screens').fetchone() != (125*len(PANELS),):
        raise ValueError('missing conditions')
    keys = ('rig', 'model', 'aircraft', 'passage', 'sky', 'scenario', 'arm', 'policy')
    for key, counts in totals.items():
        rows.append(dict(zip(keys, key, strict=True), recordings=len(support[key]),
                         passages=len({p for _, p in support[key]}), **counts))


if __name__ == '__main__':
    execute(__doc__, 'report_screen_v1', ('source', 'grid'),
            ('report_screen_study', 'report_screen', 'fit_consistency', 'pixel_clock',
             'pixel_clock_study', 'turn_study'), run)
