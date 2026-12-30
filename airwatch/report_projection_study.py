"""Calibrated single-camera projection checks on paired KDAB recordings."""
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .distinct_study import read
from .field_scale import digest
from .pixel_clock import DRAWS, GRID
from .report_projection import (CASES, CLOCKS, CODES, CUT, FPS, LOCK, MAX_GAP, MIN_COUNT,
                                distances, evaluate, inject, match, select)
from .trial_archive import execute, inherit, meta
from .turn_study import pack, unpack

DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,original INTEGER UNIQUE,passage INTEGER,seed TEXT,config TEXT,
 sky TEXT,profile TEXT,signature TEXT,trace TEXT,camera TEXT,track INTEGER,status TEXT,top INTEGER,
 second INTEGER,available BLOB);
CREATE TABLE observations(id INTEGER REFERENCES views,slot INTEGER,ax REAL,ay REAL,cx REAL,cy REAL,
 width REAL,height REAL,label TEXT,PRIMARY KEY(id,slot)) WITHOUT ROWID;
CREATE TABLE checks(id INTEGER REFERENCES views,clock TEXT,slots BLOB,reason BLOB,nominal BLOB,
 ranges BLOB,audit BLOB,PRIMARY KEY(id,clock)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,clock TEXT,axis TEXT,shift INTEGER,delta BLOB,pairs BLOB,outside BLOB,
 PRIMARY KEY(id,clock,axis,shift),FOREIGN KEY(id,clock) REFERENCES checks) WITHOUT ROWID;
"""


def locations(root, prior):
    if json.loads(root.read_bytes()) != prior['replay']:
        raise ValueError('changed model configuration')
    data = {}
    for file in root.parent.glob('*/pair.json'):
        key = json.loads(file.read_bytes())['input_sha256']
        if key in data:
            raise ValueError('duplicate image source')
        data[key] = file.parent
    return data


def first_camera(path, trace, profile, expected):
    if digest(path) != trace:
        raise ValueError('different detector trace')
    data = json.loads(path.read_bytes())
    summary = data['summary']
    if summary['profile'] != {'guarded': 'Guarded 811', 'bundled': 'Silhouette'}[profile]:
        raise ValueError('different detector')
    cam = dict(edge=summary['edge'], cameras=dict(cam0=data['cameras']['cam0']))
    if cam['cameras']['cam0'] != expected['cameras']['cam0'] or cam['edge'] != expected['edge']:
        raise ValueError('different lens')
    frames = {s['slot']: s['views'][0] for s in data['samples']}
    if (len(frames) != len(data['samples']) or list(frames) != sorted(frames)
            or not set(frames).issubset(range(480))):
        raise ValueError('bad exposure order')
    lock = select(frames)
    track = [(s, r) for s, objects in frames.items() if s >= LOCK for r in objects
             if lock.track is not None and r['track'] == lock.track]
    slots = np.array([s for s, _ in track], int)
    points = np.array([[*r['anchor_px'], r['width_px']] for _, r in track], float).reshape(-1, 3)
    if not np.isfinite(points).all() or (points[:, 2] <= 0.).any():
        raise ValueError('invalid track')
    return cam, lock, np.isin(np.arange(480), list(frames)), track, slots, points


def packets(clock, passage, name):
    scenario, arm = CLOCKS[name]
    values = clock.execute("""SELECT age_s,kept,reported,unit FROM packets JOIN clocks USING(passage,scenario)
             JOIN passages ON passages.id=passage WHERE passage=? AND scenario=? AND arm=?""",
             (passage, scenario, arm)).fetchone()
    shape = DRAWS, 12
    age = unpack(values[0], shape, '<f8')
    keep = unpack(values[1], shape, 'u1').astype(bool)
    positions = unpack(values[2], (*shape, 4), '<f8')[..., :3]
    heading = unpack(values[3], (*shape, 2), '<f8')
    return age, keep, inject(positions, heading)


def audit(lens, times, points, truth):
    """Diagnostic only. Proximity never filters the primary scores."""
    valid = times >= 0
    code = np.zeros(times.shape, 'u1')
    distance = np.full(times.shape, np.nan)
    t = times[valid]/FPS
    if len(t) and (t.min() < GRID[0] or t.max() > GRID[-1]):
        raise ValueError('audit beyond trajectory')
    pos = np.stack([np.interp(t, GRID, y) for y in truth.T], axis=-1)
    target, inside = lens.project(pos)
    dist = np.linalg.norm(target-points[valid][:, :2], axis=-1)
    close = dist < np.maximum(8., points[valid][:, 2]*.5)
    code[valid] = np.where(inside, np.where(close, 1, 2), 3)
    distance[valid] = np.linalg.norm(pos-lens.eye, axis=1)
    return distance, code


def project(db, i, name, lens, lock, slots, points, radio, truth):
    age, kept, scenarios = radio
    index, code = match(lock, slots, age, kept)
    valid = index >= 0
    observed = np.full((*valid.shape, 3), np.nan)
    observed[valid] = points[index[valid]]
    times = np.full(valid.shape, -1, int)
    times[valid] = slots[index[valid]]
    anchors = observed[..., :2]
    delta, pairs, uv, inside = evaluate(lens, scenarios, anchors, code)
    nominal = distances(lens, uv[0], anchors, valid & inside[0])
    ranges, tagged = audit(lens, times, observed, truth)
    db.execute('INSERT INTO checks VALUES (?,?,?,?,?,?,?)',
               (i, name, pack(times, '<i2'), pack(code, 'u1'), pack(nominal, '<f8'),
                pack(ranges, '<f8'), pack(tagged, 'u1')))
    db.executemany('INSERT INTO trials VALUES (?,?,?,?,?,?,?)',
        ((i, name, axis, m, pack(delta[k], '<f8'), pack(pairs[k], 'u1'), pack(~inside[k], 'u1'))
         for k, (axis, m) in enumerate(CASES)))


def summarize(db, rows, stop):
    for profile in ('bundled', 'guarded'):
        take_count, passages, selected = db.execute("""SELECT count(*),count(DISTINCT passage),
            sum(track IS NOT NULL) FROM views WHERE profile=?""", (profile,)).fetchone()
        if (take_count, passages) != (55, 9):
            raise ValueError('incomplete panel')
        for clock in CLOCKS:
            stop()
            use = {}
            for i, axis, m, delta, mask in db.execute("""SELECT id,axis,shift,delta,pairs FROM trials
                         JOIN views USING(id) WHERE profile=? AND clock=? ORDER BY id""", (profile, clock)):
                x = unpack(delta, (DRAWS*3, 2), '<f8')
                pairs = unpack(mask, (DRAWS*3,), 'u1')
                use.setdefault((axis, m), []).append((i, np.linalg.norm(x, axis=1), pairs))
            keys = None
            for key in CASES:
                ids, data, masks = zip(*use[key])
                if keys is None:
                    keys = ids
                if ids != keys or len(ids) != take_count:
                    raise ValueError('unpaired controls')
                x = np.concatenate(data)
                mask = np.concatenate(masks)
                good = np.isfinite(x)
                warnings = x >= CUT
                if key == ('control', 0):
                    control, available, flags = mask, good, warnings
                matched = good & available & (mask == control)
                rows.append(dict(profile=profile, clock=clock, axis=key[0], shift_m=key[1],
                    recordings=take_count, passages=passages, locks=selected, windows=len(x),
                    usable=int(good.sum()), warnings=int(warnings.sum()), matched=int(matched.sum()),
                    matched_warnings=int((matched & warnings).sum()), matched_control=int((matched & flags).sum()),
                    gained_alerts=int((matched & warnings & ~flags).sum()),
                    lost_alerts=int((matched & flags & ~warnings).sum()),
                    median_scaled=round(float(np.median(x[good])), 6) if good.any() else None))


def run(a, db, stop, rows):
    db.executescript(DDL)
    with (read(a.source) as clock, read(a.grid) as grid, read(a.pairs) as pairs, read(a.vectors) as vectors):
        settings = dict(cases=CASES, clocks=CLOCKS, codes=CODES, cut=CUT, fps=FPS, lock=LOCK,
                        min_count=MIN_COUNT, gap_s=MAX_GAP, draws=DRAWS, numpy=np.__version__,
                        audit=['missing', 'near', 'far', 'outside'])
        parent = inherit(db, clock, 'pixel_clock_v1', settings, ('grid', 'vectors', 'pixel_clock', 'turn_study'))
        hashes = meta(db)['hashes']
        chain = parent['grid']['parent']['hashes']
        if (chain['pairs'] != hashes['pairs'] or chain['optics'] != digest(Path(__file__).parents[1]/'optics.py')
                or meta(pairs)['study'] != 'frozen_pairs_v1'):
            raise ValueError('changed inputs')
        history = meta(pairs)['weather']['sources']
        paths = {k: locations(getattr(a, k), history[k]) for k in ('original', 'new')}
        mapping = {i: (p, sha, profile) for i, p, sha, profile in clock.execute(
            "SELECT id,passage,source,model FROM takes WHERE rig='fixed'")}
        for i, original, seed, config, sky, profile, sha in grid.execute("""SELECT id,original_id,seed,
                config,sky,profile,source FROM takes WHERE rig='fixed' ORDER BY id"""):
            stop()
            passage, sig, detector = mapping[i]
            cohort, trace, lens_data, *refs = pairs.execute("""SELECT cohort,trace,lens,source,config,sky,
                seed,profile FROM takes WHERE id=?""", (original,)).fetchone()
            if refs != [sha, config, sky, seed, profile] or (sig, detector) != (sha, profile):
                raise ValueError('unmatched input')
            path = paths[cohort][sha]/profile/'motion.json'
            cam, lock, present, track, slots, points = first_camera(path, trace, profile, json.loads(lens_data))
            lens = lens_from_record(cam, 0, True)
            db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (i, original, passage, seed, config, sky, profile, sha, trace, json.dumps(cam),
                 lock.track, lock.status, lock.count, lock.second, pack(present, 'u1')))
            db.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?)',
                ((i, s, *r['anchor_px'], *r['center_px'], r['width_px'], r['height_px'], r['model'])
                 for s, r in track))
            target = np.asarray(vectors.execute("""SELECT t_s,e,north,up FROM targets
                               WHERE config=? ORDER BY tick""", (config,)).fetchall())
            np.testing.assert_allclose(target[:, 0], GRID, atol=1.e-7, rtol=0.)
            for clock_name in CLOCKS:
                project(db, i, clock_name, lens, lock, slots, points,
                        packets(clock, passage, clock_name), target[:, 1:])
            if (i-15) % 20 == 0:
                db.commit()
                print('Compared', i-15, flush=True)
        summarize(db, rows, stop)
        if len(rows) != 264 or db.execute('SELECT count(*) FROM trials').fetchone()[0] != 14520:
            raise ValueError('incomplete projection comparisons')


if __name__ == '__main__':
    execute(__doc__, 'report_projection_v1', ('source', 'grid', 'pairs', 'vectors', 'original', 'new'),
            ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study'), run)
