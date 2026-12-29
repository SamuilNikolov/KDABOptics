"""Replay bounded lighting uncertainty and pooled fallback on rotating KDAB stereo states."""
import json

import numpy as np

from .anchor_depth import adjust
from .anchor_depth_study import Take, describe, fit, measurements, reports, score
from .distinct_study import read
from .sky_choice import GAINS, SKIES, Record, templates
from .sky_guard import FLOOR, LIMITS, METHODS, TEST, decide, radius, stress
from .trial_archive import execute, inherit
from .turn_study import pack, unpack

MODEL = 'huber'
TIMES = ('same', 'late100')
GAINS_ALL = (*GAINS, *TEST)
DDL = """
CREATE TABLE bounds(seed TEXT PRIMARY KEY,limits TEXT);
CREATE TABLE colors(id INTEGER,gain TEXT,x TEXT,distance TEXT,eligible INTEGER,weights TEXT,
 PRIMARY KEY(id,gain)) WITHOUT ROWID;
CREATE TABLE choices(id INTEGER,gain TEXT,method TEXT,action TEXT,
 PRIMARY KEY(id,gain,method),FOREIGN KEY(id,gain) REFERENCES colors) WITHOUT ROWID;
CREATE TABLE blends(id INTEGER,gain TEXT,state BLOB,reason BLOB,
 PRIMARY KEY(id,gain)) WITHOUT ROWID;
CREATE TABLE links(id INTEGER PRIMARY KEY,original INTEGER UNIQUE);
CREATE VIEW parameters AS SELECT links.id,choices.id AS original,gain,method,action,
 x,distance,eligible,weights FROM links JOIN (choices JOIN colors USING(id,gain))
 ON links.original=choices.id;
"""


def design(db, src, grid):
    data = {(i, g): np.array([r, v, b]) for i, g, r, v, b in src.execute(
        'SELECT id,gain,r,g,b FROM features')}
    fixed = [Record(i, seed, sky, data[i, 'original']) for i, seed, sky in grid.execute(
        "SELECT id,seed,sky FROM takes WHERE profile='guarded' AND rig='fixed' ORDER BY id")]
    actions, weights = {}, {}
    for seed, training, proto in src.execute('SELECT * FROM folds'):
        bank, ids = templates(fixed, seed)
        if json.loads(training) != ids:
            raise ValueError('unexpected training split')
        np.testing.assert_array_equal(bank, json.loads(proto))
        limits = radius(bank)
        db.execute('INSERT INTO bounds VALUES (?,?)', (seed, json.dumps(limits.tolist())))
        for r in fixed:
            if r.seed != seed:
                continue
            for gain in GAINS_ALL:
                x = data[r.i, gain] if gain in GAINS else stress(r.x, gain)
                decision, d, w = decide(x, bank, limits)
                weights[r.i, gain] = w
                actions[r.i, gain] = decision
                db.execute('INSERT INTO colors VALUES (?,?,?,?,?,?)', (r.i, gain, json.dumps(x.tolist()),
                           json.dumps(d.tolist()), int((d <= limits).sum()), json.dumps(w.tolist())))
                db.executemany('INSERT INTO choices VALUES (?,?,?,?)',
                               ((r.i, gain, k, v) for k, v in decision.items()))
    if len(actions) != len(GAINS_ALL)*55:
        raise ValueError('missing fixed recordings')
    return fixed, actions, weights


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.choice) as src, read(a.transfer) as transfer, read(a.depth) as depth,
          read(a.source) as clock, read(a.grid) as grid, read(a.moving) as moving,
          read(a.cues) as cues, read(a.vectors) as vectors):
        settings = dict(model=MODEL, times=TIMES, limits=LIMITS, floor=FLOOR, test=TEST,
                        methods=METHODS, gains=GAINS, arm='shared', numpy=np.__version__)
        inherit(db, src, 'sky_choice_v1', settings, ('transfer', 'depth', 'source', 'grid', 'moving',
            'cues', 'vectors', 'sky_choice', 'sky_choice_study', 'anchor_depth', 'anchor_depth_study',
            'pixel_clock', 'turn_study', 'grid_fit', 'stereo_stream'))
        fixed, actions, weights = design(db, src, grid)
        passage = dict(clock.execute('SELECT id,passage FROM takes'))
        takes = [Take(*row, passage[row[0]]) for row in grid.execute("""SELECT id,rig,sky,seed,aircraft,
            start_s,config,first_slot,original_id FROM takes WHERE rig='moving' ORDER BY id""")]
        links = dict(src.execute('SELECT DISTINCT id,original FROM trials'))
        db.executemany('INSERT INTO links VALUES (?,?)', links.items())
        target, states = {}, {}
        for t in takes:
            stop()
            i = t.i
            original = links[i]
            (row,) = grid.execute('SELECT seed,config,sky FROM takes WHERE id=?', (original,)).fetchall()
            if row != (t.seed, t.config, t.sky):
                raise ValueError('different frame')
            target[i] = np.asarray(vectors.execute("""SELECT e,north,up,ve,vn,vu FROM targets
                      WHERE config=? ORDER BY tick""", (t.config,)).fetchall())
            states[i] = {s: unpack(x, (131, 6), '<f8') for s, x in transfer.execute(
                'SELECT preset,state FROM trials WHERE id=? AND model=?', (i, MODEL))}
            slots, raw, _, _, f = measurements(t, None, moving, cues)
            missing = {s for s, in grid.execute("SELECT slot FROM fits WHERE id=? AND status='no_image'", (i,))}
            models = {s: json.loads(m) for s, m in depth.execute('SELECT sky,model FROM models WHERE seed=?',
                                                               (t.seed,))}
            points = np.stack([adjust(raw, f, models[s], MODEL) for s in SKIES])
            for gain in GAINS_ALL:
                x, z = fit(t, slots, np.einsum('s,sij->ij', weights[original, gain], points), missing)
                if gain in GAINS:
                    reference = src.execute("""SELECT state,reason FROM trials WHERE id=? AND gain=?
                        AND selector='mixture' AND model=?""", (i, gain, MODEL)).fetchone()
                    if (pack(x, '<f8'), pack(z, 'u1')) != reference:
                        raise ValueError('inconsistent mixture')
                states[i]['mixture', gain] = x
                db.execute('INSERT INTO blends VALUES (?,?,?,?)', (i, gain, pack(x, '<f8'), pack(z, 'u1')))
        if db.execute('SELECT count(*) FROM parameters').fetchone()[0] != 15*len(GAINS_ALL)*len(METHODS):
            raise ValueError('missing moving takes')
        def merge(pool):
            return np.concatenate([pool[t.i] for t in takes])
        truth = merge(target)
        pooled = merge({t.i: states[t.i]['pooled'] for t in takes})
        for scenario in TIMES:
            stop()
            cache = {}
            for t in takes:
                radio = reports(clock, t.passage, scenario)
                cache[t.i] = {k: score(x, radio) for k, x in states[t.i].items()}
            def results(keys):
                by_id = {i: cache[i][k] for i, k in keys.items()}
                return {k: merge({i: packet[k] for i, packet in by_id.items()})
                        for k in by_id[takes[0].i]}
            base = results({t.i: 'pooled' for t in takes})
            for gain in GAINS_ALL:
                stop()
                for method in METHODS:
                    def choice(i):
                        return actions[i, gain][method]
                    def key(i):
                        action = choice(links[i])
                        return (action, gain) if action == 'mixture' else action
                    choices = {i: key(i) for i in links}
                    estimates = merge({i: states[i][k] for i, k in choices.items()})
                    stats = describe(estimates, pooled, truth, results(choices), base)
                    def counts(group):
                        assigned = [(choice(i), sky) for i, sky in group]
                        if method == 'mixture':
                            return None, None
                        return (sum(k == 'pooled' for k, _ in assigned),
                                sum(k not in ('pooled', sky) for k, sky in assigned))
                    ff, fw = counts((r.i, r.sky) for r in fixed)
                    mf, mw = counts((links[t.i], t.sky) for t in takes)
                    rows.append(dict(scenario=scenario, gain=gain, method=method,
                        fixed=len(fixed), fixed_pool=ff, fixed_wrong=fw, moving=len(takes),
                        moving_pool=mf, moving_wrong=mw, **stats))
    if len(rows) != len(TIMES)*len(GAINS_ALL)*len(METHODS):
        raise ValueError('incomplete replay')


if __name__ == '__main__':
    execute(__doc__, 'sky_guard_v1', ('choice', 'transfer', 'depth', 'source', 'grid', 'moving',
            'cues', 'vectors'), ('sky_guard', 'sky_guard_study', 'sky_choice', 'sky_choice_study',
            'anchor_depth', 'anchor_depth_study', 'pixel_clock', 'turn_study', 'grid_fit', 'stereo_stream'), run)
