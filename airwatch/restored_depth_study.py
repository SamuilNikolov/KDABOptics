"""Compare frozen anchor corrections after restoring the rainy second-camera track."""
import json
import numpy as np

from . import second_lock
from .anchor_depth import MODEL, adjust, geometry
from .anchor_depth_study import RULES, reports
from .anchor_offsets import Model
from .bounded_anchor import apply
from .distinct_study import read
from .live_delivery import select_motion
from .live_group_audit import replay
from .pair_motion import intersect
from .pixel_clock import DRAWS, evaluate
from .stereo_stream import causal
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack
from .witness_gate import witness
from .witness_study import comparison, load_trace, observations

CASES = (('same', 'known'), ('same', 'shared'), ('late100', 'shared'))
DDL = """
CREATE TABLE states(id INTEGER,method TEXT,state BLOB,reason BLOB,PRIMARY KEY(id,method)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,method TEXT,scenario TEXT,arm TEXT,code BLOB,residual BLOB,unit BLOB,
 PRIMARY KEY(id,method,scenario,arm),FOREIGN KEY(id,method) REFERENCES states) WITHOUT ROWID;
"""
REASONS = ('supported', 'before_lock', 'no_image', 'sparse', 'rejected')


def restore_pairs(data):
    group, traces = replay(data)
    key, first = select_motion(traces)
    samples = data['samples']
    proposals, _ = second_lock.windows(group, traces, samples)
    first_eye = observations(samples, key)
    allowed = {s: p for s, p in proposals.items() if
               witness(group.lenses[0], s, p.prediction, first_eye).accepts()}
    tracks, _, log = second_lock.follow(group, traces, samples, allowed, 'replace')
    changes = [s for s, *_, reason in log if reason == 'replace']
    if len(tracks) != 2 or len(changes) != 1:
        raise ValueError('different recovered track')
    return group.lenses, [t.matches for t in tracks], first, changes[0], {s['slot'] for s in samples}


def treatments(lenses, matches, per_eye, models):
    slots = np.array([s for s, a, b in matches], int)
    boxes = np.array([[(*r[j]['anchor_px'], *r[j]['center_px'], r[j]['width_px'], r[j]['height_px'])
                       for r in matches] for j in (1, 2)])
    def solve(name):
        rays = [lens.rays(model.predict(box, lens, name)) for lens, model, box
                in zip(lenses, per_eye, boxes, strict=True)]
        hit = intersect(lenses[0].eye, rays[0][0], lenses[1].eye, rays[1][0])
        if not (rays[0][1] & rays[1][1] & hit.valid).all():
            raise ValueError('uncertified stereo correspondence')
        return hit.midpoint
    raw, center, full = (solve(k) for k in ('anchor', 'center_x', 'offset'))
    features = geometry(lenses, boxes, raw)
    cap = apply(raw, full, 'cap4')
    points = dict(anchor=raw, cap4=cap, full=full, center_x=center, blend=.5*(cap+center))
    for k in MODEL:
        points[k] = adjust(raw, features, models[k.startswith('sky_')], k)
    return slots, points


def fit(parts, method, first, switch, seen):
    """Preserve the original causal fit and never merge data across identities."""
    state = np.full((131, 6), np.nan)
    reason = np.zeros(131, 'u1')
    for tick, s in enumerate(range(45, 436, 3)):
        if s < first:
            reason[tick] = 1
        elif s not in seen:
            reason[tick] = 2
        else:
            slots, points = parts[int(s >= switch)]
            selected = (slots >= s-60) & (slots <= s)
            if selected.sum() < 24:
                reason[tick] = 3
                continue
            pred = causal(slots[selected]/30., points[method][selected], s/30.)
            if pred is None:
                reason[tick] = 4
            else:
                state[tick] = pred.ravel()
    return state, reason


def describe(x, old, truth, switch):
    good = np.isfinite(x[:, 0])
    def mean(y):
        return round(float(np.mean(y)), 5) if len(y) else None
    result = dict(supported=int(good.sum()))
    tail = np.arange(45, 436, 3) >= switch
    common = tail & good & np.isfinite(old[:, 0])
    for name, mask, estimate in [('recovered', tail & good, x), ('paired', common, x),
                                 ('prior', common, old)]:
        e, t = estimate[mask], truth[mask]
        dist = np.linalg.norm(e[:, :3]-t[:, :3], axis=1)
        speed = np.linalg.norm(e[:, 3:5], axis=1)-np.linalg.norm(t[:, 3:5], axis=1)
        values = dict(n=len(t), position_m=mean(dist), over20_m=int((dist >= 20.).sum()),
                      height_m=mean(np.abs(e[:, 2]-t[:, 2])), speed_mps=mean(abs(speed)))
        result.update({name+'_'+k: v for k, v in values.items()})
    return result


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.gates) as gates, read(a.source) as src, read(a.depth) as depth,
          read(a.moving) as moving, read(a.proj) as proj, read(a.clock) as clock):
        own = meta(db)['hashes']
        cfg = dict(methods=RULES, cases=CASES, status=REASONS)
        prior = inherit(db, gates, 'witness_gate_v1', cfg, ('source', 'proj', 'fixed', 'clock',
            'live_group', 'live_delivery', 'live_pair', 'live_group_audit', 'pixel_audit', 'second_lock',
            'witness_gate', 'witness_study', 'pixel_clock', 'stereo_stream', 'turn_study'))
        parent = meta(depth)
        if (prior['hashes']['moving'] != own['rotation'] or parent['study'] != 'anchor_depth_v1'
                or parent['hashes']['source'] != own['clock']
                or any(parent['hashes'][k] != own[k] for k in ('anchor_depth', 'anchor_depth_study',
                                                              'bounded_anchor', 'moving'))
                or meta(moving)['hashes']['anchor_offsets'] != own['anchor_offsets']):
            raise ValueError('different measurement or calibration archives')
        db.execute("INSERT INTO meta VALUES ('depth',?)", (json.dumps(parent),))
        query = """SELECT id,source,mode,job,trace,seed_hex,sky FROM takes
                   WHERE config='raised' AND sky='cold-front' ORDER BY id"""
        for i, source, mode, job, trace, seed, sky in src.execute(query):
            stop()
            root = (a.fixed if mode == 'trim' else a.rotation).parent
            lenses, matches, first, switch, seen = restore_pairs(load_trace(root, job, trace))
            folds = moving.execute("""SELECT fold_a,fold_b FROM inputs JOIN takes USING(id)
                    WHERE seed=? AND source=?""", (seed, source)).fetchone()
            offsets = [Model(**{k: np.asarray(v, float) for k, v in json.loads(fold).items()}) for fold in folds]
            models = [json.loads(depth.execute('SELECT model FROM models WHERE seed=? AND sky=?',
                                 (seed, name)).fetchone()[0]) for name in ('all', sky)]
            parts = [treatments(lenses, obs, offsets, models) for obs in matches]
            result = {}
            for method in RULES:
                state, code = fit(parts, method, first, switch, seen)
                db.execute('INSERT INTO states VALUES (?,?,?,?)', (i, method, pack(state, '<f8'), pack(code, 'u1')))
                result[method] = state
            ref = gates.execute("SELECT state FROM trials WHERE id=? AND policy='bearing'", (i,)).fetchone()
            np.testing.assert_allclose(result['anchor'], unpack(ref[0], (131, 6), '<f8'),
                                       atol=1.e-7, rtol=0., equal_nan=True)
            truth = np.asarray(proj.execute("""SELECT true_e,true_n,true_u,true_ve,true_vn,true_vu
                    FROM states WHERE sha=? AND mode=? ORDER BY tick""", (source, mode)).fetchall())
            passage = clock.execute('SELECT passage FROM takes WHERE source=? AND rig=?',
                                    (source, 'moving')).fetchone()[0]
            for case, arm in CASES:
                radio = reports(clock, passage, case)
                if arm == 'known':
                    radio = (np.full((DRAWS, 12), .5), *radio[1:])
                baseline = evaluate(*comparison(result['anchor'], radio)[1:])
                for method, state in result.items():
                    trial = comparison(state, radio)
                    db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?)', (i, method, case, arm,
                        pack(trial[0], 'u1'), pack(trial[1], '<f8'), pack(trial[2], '<f8')))
                    events = evaluate(*trial[1:])
                    common = events['available'] & baseline['available']
                    stats = describe(state, result['anchor'], truth, switch)
                    stats.update({k: int(v.sum()) for k, v in events.items()})
                    for prefix, panel in [('matched', events), ('prior', baseline)]:
                        stats.update({prefix+'_'+k: int((v & common).sum()) for k, v in panel.items()})
                    rows.append(dict(mode=mode, scenario=case, arm=arm, method=method, change_s=switch/30., **stats))
    if len(rows) != 2*len(RULES)*len(CASES):
        raise ValueError('incomplete experiment')


if __name__ == '__main__':
    execute(__doc__, 'restored_depth_v1', ('gates', 'source', 'depth', 'moving', 'proj', 'fixed',
            'rotation', 'clock'), ('restored_depth_study', 'anchor_depth', 'anchor_depth_study',
            'anchor_offsets', 'bounded_anchor', 'live_group', 'live_delivery', 'live_pair',
            'live_group_audit', 'pixel_audit', 'second_lock', 'witness_gate', 'witness_study',
            'pixel_clock', 'stereo_stream', 'turn_study', 'pair_motion'), run)
