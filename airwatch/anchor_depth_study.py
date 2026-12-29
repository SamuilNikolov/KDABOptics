"""Evaluate held-out optical depth calibration on fixed and rotating KDAB observations."""
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .anchor_depth import Batch, CAP_M, HUBER, MODEL, PENALTY, adjust, geometry, train
from .bounded_anchor import apply
from .distinct_study import read
from .field_scale import digest
from .grid_fit import fit_slots
from .moving_audit import px
from .pixel_clock import DRAWS, evaluate, optical, windows
from .pixel_clock_study import track
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

RULES = ('cap4', 'anchor', 'full', 'center_x', 'blend', *MODEL)
SCENARIOS = ('same', 'late100')
DDL = """
CREATE TABLE models(seed TEXT,sky TEXT,model TEXT,PRIMARY KEY(seed,sky)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,method TEXT,state BLOB,reason BLOB,
 PRIMARY KEY(id,method)) WITHOUT ROWID;
"""
STATUS = ('supported', 'no_track', 'before_lock', 'no_image', 'sparse', 'rejected')


@dataclass
class Take:
    i: int
    rig: str
    sky: str
    seed: str
    actor: str
    start: float
    config: str
    first: int
    original: int
    passage: int


def measurements(take, pairs, moving, cues):
    fixed = take.rig == 'fixed'
    if fixed:
        record = pairs.execute('SELECT lens FROM takes WHERE id=?', (take.original,)).fetchone()[0]
        info = json.loads(record)
    else:
        record = moving.execute('SELECT lens FROM inputs WHERE id=?', (take.original,)).fetchone()[0]
        info = dict(edge=1280, cameras=json.loads(record))
    lenses = [lens_from_record(info, j, True) for j in (0, 1)]
    data = np.asarray(cues.execute("""SELECT slot,x,y,z,dx,dy,dz,cx,cy,cz FROM cues
                      WHERE id=? ORDER BY slot""", (take.i,)).fetchall(), float).reshape(-1, 10)
    slots = data[:, 0].astype(int)
    source = pairs if fixed else moving
    table = 'pairs' if fixed else 'measurements'
    views = []
    for j in (0, 1):
        values = np.asarray(source.execute(f"""SELECT slot,ax,ay,cx,cy,width,height FROM {table}
                  WHERE id=? AND eye=? ORDER BY slot""", (take.original, j)).fetchall(), float).reshape(-1, 7)
        if not np.array_equal(values[:, 0], slots):
            raise ValueError('unmatched boxes')
        views.append(values[:, 1:])
    return slots, data[:, 1:4], data[:, 4:7], data[:, 7:], geometry(lenses, np.asarray(views), data[:, 1:4])


def fit(take, slots, points, missing):
    state = np.full((131, 6), np.nan)
    status = np.zeros(131, 'u1')
    for j, slot in enumerate(range(45, 436, 3)):
        if take.first is None:
            status[j] = 1
        elif slot < take.first:
            status[j] = 2
        elif slot in missing:
            status[j] = 3
        elif slots.searchsorted(slot, 'right')-slots.searchsorted(slot-60) < 24:
            status[j] = 4
        else:
            result = fit_slots(slots, points, slot)
            if result is None:
                status[j] = 5
            else:
                state[j] = result.ravel()
    return state, status


def reports(clock, passage, scenario):
    row = clock.execute("""SELECT age_s,kept,reported,unit FROM packets
           JOIN clocks USING(passage,scenario) JOIN passages ON passages.id=passage
           WHERE passage=? AND scenario=? AND arm='shared'""", (passage, scenario)).fetchone()
    return (unpack(row[0], (DRAWS, 12), '<f8'), unpack(row[1], (DRAWS, 12), 'u1').astype(bool),
            unpack(row[2], (DRAWS, 12, 4), '<f8'), unpack(row[3], (DRAWS, 12, 2), '<f8'))


def score(state, radio):
    age, kept, reported, unit = radio
    image, codes = optical(state, age, kept)
    valid = codes == 0
    return evaluate(windows(reported-image, valid), windows(unit, valid))


def describe(state, ref, truth, new, old):
    supported = np.isfinite(state[:, 0])
    common = supported & np.isfinite(ref[:, 0])
    overlap = new['available'] & old['available']
    out = dict(scheduled=len(state), supported=int(supported.sum()), paired=int(common.sum()),
               windows=len(overlap), matched=int(overlap.sum()))
    def avg(x):
        return round(float(x.mean()), 5) if len(x) else None
    for name, s, mask in [('all', state, supported), ('paired', state, common), ('prior', ref, common)]:
        x, y = s[mask], truth[mask]
        dist = np.linalg.norm(x[:, :3]-y[:, :3], axis=1)
        v = np.linalg.norm(x[:, 3:5], axis=1)-np.linalg.norm(y[:, 3:5], axis=1)
        out.update({name+'_'+k: value for k, value in dict(position_m=avg(dist),
                    over20_m=int((dist >= 20).sum()), height_m=avg(abs(x[:, 2]-y[:, 2])),
                    speed_mps=avg(abs(v))).items()})
    for k, value in new.items():
        out[k] = int(value.sum())
        if k != 'available':
            out['matched_'+k] = int((value & overlap).sum())
            out['prior_'+k] = int((old[k] & overlap).sum())
    return out


def experiment(db, stop, rows, source, grid, pairs, moving, cues, vectors):
    passage = dict(source.execute('SELECT id,passage FROM takes'))
    takes = [Take(*row, passage[row[0]]) for row in grid.execute("""SELECT id,rig,sky,seed,aircraft,
        start_s,config,first_slot,original_id FROM takes WHERE profile='guarded' ORDER BY id""")]
    if len(takes) != 70 or len({t.seed for t in takes}) != 5:
        raise ValueError('incomplete flight split')
    records = {}
    batches = []
    for t in takes:
        stop()
        rec = measurements(t, pairs, moving, cues)
        records[t.i] = rec
        if t.rig != 'fixed' or not len(rec[0]):
            continue
        slots, raw, _, _, features = rec
        _, start, actor, path, _ = px.reference(t.config)
        if start != t.start or actor != t.actor:
            raise ValueError('changed calibration source')
        y = ((path(start+slots/30.)-raw)*features.axis).sum(1)/features.meters
        batches.append(Batch(t.i, t.seed, t.start, t.sky, features.x, y))
    models = {}
    for seed, sky in sorted({(t.seed, sky) for t in takes for sky in ('all', t.sky)}):
        stop()
        model = train(batches, seed, None if sky == 'all' else sky)
        if model['seeds'] != 4:
            raise ValueError('missing calibration seed')
        models[seed, sky] = model
        db.execute('INSERT INTO models VALUES (?,?,?)', (seed, sky, json.dumps(model)))
    groups = defaultdict(list)
    for t in takes:
        for key in [('all', 'all'), (t.actor, 'all'), ('all', t.sky), (t.actor, t.sky)]:
            groups[t.rig, *key].append(t.i)
        slots, raw, delta, center, features = records[t.i]
        cap = apply(raw, raw+delta, 'cap4')
        fixed = dict(cap4=cap, anchor=raw, full=raw+delta, center_x=center, blend=.5*(cap+center))
        missing = {s for s, in grid.execute("SELECT slot FROM fits WHERE id=? AND status='no_image'", (t.i,))}
        for method in RULES:
            stop()
            if method in fixed:
                points = fixed[method]
            else:
                m = models[t.seed, t.sky if method.startswith('sky_') else 'all']
                points = adjust(raw, features, m, method)
            state, reason = fit(t, slots, points, missing)
            if method == 'cap4':
                np.testing.assert_allclose(state, track(grid, t.i), rtol=0., atol=1.e-7)
            db.execute('INSERT INTO trials VALUES (?,?,?,?)',
                       (t.i, method, pack(state, '<f8'), pack(reason, 'u1')))
        if t.i % 10 == 0:
            db.commit()
            print('Fitted', t.i, flush=True)
    truth = {t.i: np.asarray(vectors.execute('''SELECT e,north,up,ve,vn,vu FROM targets
        WHERE config=? ORDER BY tick''', (t.config,)).fetchall()) for t in takes}
    for scenario in SCENARIOS:
        radio = {g: reports(source, g, scenario) for g in set(passage.values())}
        for method in RULES:
            stop()
            states = {i: unpack(b, (131, 6), '<f8') for i, b in db.execute(
                      'SELECT id,state FROM trials WHERE method=?', (method,))}
            results = {i: score(x, radio[passage[i]]) for i, x in states.items()}
            if method == 'cap4':
                base, ref = states, results
            for (rig, actor, sky), ids in groups.items():
                def merge(panel):
                    return np.concatenate([panel[i] for i in ids])
                def combine(panel):
                    return {k: np.concatenate([panel[i][k] for i in ids]) for k in panel[ids[0]]}
                stats = describe(merge(states), merge(base), merge(truth), combine(results), combine(ref))
                rows.append(dict(rig=rig, aircraft=actor, sky=sky, scenario=scenario, method=method,
                                 takes=len(ids), passages=len({passage[i] for i in ids}), **stats))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as source, read(a.grid) as grid, read(a.pairs) as pairs,
          read(a.moving) as moving, read(a.cues) as cues, read(a.vectors) as vectors):
        settings = dict(methods=RULES, cap_m=CAP_M, penalty=PENALTY, huber=HUBER,
                        codes=STATUS, scenarios=SCENARIOS, arm='shared')
        parent = inherit(db, source, 'pixel_clock_v1', settings,
                         ('grid', 'vectors', 'pixel_clock', 'pixel_clock_study', 'turn_study'))
        own = meta(db)['hashes']
        if (parent['grid']['hashes']['source'] != own['cues']
                or any(parent['grid']['parent']['hashes'][k] != own[k] for k in ('pairs', 'moving'))
                or any(parent['grid']['hashes'][k] != own[k] for k in ('stereo_stream', 'bounded_anchor', 'grid_fit'))
                or any(parent['grid']['parent']['hashes'][k] != digest(Path(__file__).resolve().parents[1]/(k+'.py'))
                       for k in ('flight', 'optics'))):
            raise ValueError('changed geometry or detector records')
        experiment(db, stop, rows, source, grid, pairs, moving, cues, vectors)


if __name__ == '__main__':
    execute(__doc__, 'anchor_depth_v1', ('source', 'grid', 'pairs', 'moving', 'cues', 'vectors'),
            ('anchor_depth', 'anchor_depth_study', 'pixel_clock', 'pixel_clock_study', 'turn_study',
             'stereo_stream', 'bounded_anchor', 'grid_fit', 'pixel_audit'), run)
