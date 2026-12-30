"""Audit camera A reproduction and the sensitivity to requiring paired exposures."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sqlite3

import numpy as np

from optics import lens_from_record
from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .paired_models import PROFILES
from .pixel_clock import DRAWS
from .report_projection import CASES, CUT, LOCK, evaluate, match, select
from .report_projection_study import packets
from .reserve_protocol import identifier
from .single_replay import compare, config, provenance, read_trace, slots
from .trial_archive import inherit, meta
from .turn_study import pack, unpack


ARMS = tuple(case for case in CASES if abs(case[1]) in (0, 25))
SHAPE = (DRAWS, 12)
DDL = """
CREATE TABLE views(id INTEGER PRIMARY KEY,passage INTEGER,signature TEXT,profile TEXT,
 trace TEXT,checkpoint TEXT,common INTEGER,left_n INTEGER,right_n INTEGER,
 b_failed INTEGER,b_unregistered BLOB,exact INTEGER,archived INTEGER,shared INTEGER,
 added INTEGER,removed INTEGER,label_changes INTEGER,max_abs_px REAL,UNIQUE(signature,profile));
CREATE TABLE locks(id INTEGER REFERENCES views,schedule TEXT,track INTEGER,status TEXT,
 top INTEGER,second INTEGER,present BLOB,slots BLOB,reason BLOB,PRIMARY KEY(id,schedule)) WITHOUT ROWID;
CREATE TABLE points(id INTEGER,schedule TEXT,slot INTEGER,ax REAL,ay REAL,cx REAL,cy REAL,
 width REAL,height REAL,label TEXT,PRIMARY KEY(id,schedule,slot),
 FOREIGN KEY(id,schedule) REFERENCES locks) WITHOUT ROWID;
CREATE TABLE scores(id INTEGER,schedule TEXT,axis TEXT,shift INTEGER,delta BLOB,pairs BLOB,
 PRIMARY KEY(id,schedule,axis,shift),FOREIGN KEY(id,schedule) REFERENCES locks) WITHOUT ROWID;
"""


def choose(frames):
    """Repeat the frozen lock with no knowledge of the other schedule."""
    if not frames or [s for s, _ in frames] != sorted({s for s, _ in frames}):
        raise ValueError('bad exposure order')
    lock = select(dict(frames))
    rows = {}
    if lock.track is not None:
        for s, items in frames:
            if s < LOCK:
                continue
            for r in items:
                if r['track'] == lock.track:
                    if s in rows:
                        raise ValueError('duplicate locked observation')
                    row = (*r['anchor_px'], *r['center_px'], r['width_px'], r['height_px'], r['model'])
                    if len(row) != 7 or not np.isfinite(row[:-1]).all() or min(row[4:6]) <= 0.:
                        raise ValueError('bad selected observation')
                    rows[s] = row
    return lock, rows


def associations(lock, rows, age, keep):
    exposures = np.array(list(rows), dtype=int)
    indices, reason = match(lock, exposures, age, keep)
    valid = indices >= 0
    times = np.full(SHAPE, -1, int)
    points = np.full((*SHAPE, 2), np.nan)
    times[valid] = exposures[indices[valid]]
    xy = np.array([v[:2] for v in rows.values()], float).reshape(-1, 2)
    points[valid] = xy[indices[valid]]
    return times, reason, points


def verify_files(root, cohort, paired, counts):
    names, key = config(root, paired)
    if len(names) != counts:
        raise ValueError('different recording cohort')
    for j, name in enumerate(names):
        pair = root/name
        info = json.loads((pair/'pair.json').read_bytes())
        if info['config_sha256'] != key or info['order'] != [PROFILES[j % 2], PROFILES[1-j % 2]]:
            raise ValueError('different paired manifest')
        for profile in PROFILES:
            yield (info['input_sha256'], profile), (pair/profile/'motion.json', info['outputs'][profile], cohort)


def checkpoint(folder, proof, header):
    name = identifier(header)+'.zlib'
    path = folder/name
    if digest(path) != proof.pop(name):
        raise ValueError('changed replay file')
    item = read_trace(path)
    if item['header'] != header or item['proof'] != identifier(item['payload']):
        raise ValueError('damaged payload')
    return name, item['payload']


def inputs(a, paths, proof, stamp, row):
    signature, profile = row['signature'], row['profile']
    path, trace, cohort = paths.pop((signature, profile))
    if trace != row['trace'] or digest(path) != trace:
        raise ValueError('different paired trace')
    folder = (a.inputs if cohort == 'original' else a.extra)/path.parent.parent.name
    cap = [json.loads((folder/k/'capture.json').read_bytes()) for k in ('0', '1')]
    both, left, right = slots(*cap)
    camera = dict(edge=cap[0]['edge'], cameras=dict(cam0=cap[0]['cameras']['cam0']))
    if camera != json.loads(row['camera']):
        raise ValueError('changed camera calibration')
    header = dict(version=stamp, cohort=cohort, source=signature, profile=profile,
                  trace=trace, right_frames=len(right))
    name, payload = checkpoint(a.archive.parent, proof, header)
    common = payload['common']
    full = common if payload['full'] is None else payload['full']
    if ([s for s, _ in common] != both or [s for s, _ in full] != left or
            (payload['full'] is None) != (both == left) or
            both != np.flatnonzero(unpack(row['available'], (480,), 'u1')).tolist()):
        raise ValueError('different raw exposure membership')
    old = json.loads(path.read_bytes())['samples']
    stats = compare(common, [(x['slot'], x['views'][0]) for x in old])
    if stats != payload['stats'] or stats['exact'] != len(common):
        raise ValueError('reproduction mismatch, inspect saved frame comparisons')
    failed = [x['slot'] for x in old if not x['available']]
    return name, camera, common, full, len(right), failed, stats


def replay(db, primary, clock, row, data):
    name, camera, common, full, right, failed, stats = data
    i = row['id']
    db.execute('INSERT INTO views VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
               (i, row['passage'], row['signature'], row['profile'], row['trace'], name, len(common),
                len(full), right, len(failed), pack(np.isin(np.arange(480), failed), 'u1'),
                *(stats[k] for k in ('exact', 'archived', 'shared', 'added', 'removed',
                                     'label_changes', 'max_abs_px'))))
    lens = lens_from_record(camera, 0, True)
    choices = [(s, f, *choose(f)) for s, f in [('common', common), ('full', full)]]
    age, keep, reports = packets(clock, row['passage'], 'shared')
    cases = reports[[CASES.index(arm) for arm in ARMS]]
    for schedule, frames, lock, rows in choices:
        selected = lock.track, lock.status, lock.count, lock.second
        times, reason, points = associations(lock, rows, age, keep)
        delta, masks, _, inside = evaluate(lens, cases, points, reason)
        if schedule == 'common':
            observed = primary.execute('SELECT * FROM observations WHERE id=? ORDER BY slot', (i,))
            if (selected != tuple(row[k] for k in ('track', 'status', 'top', 'second'))
                    or rows != {x['slot']: tuple(x)[2:] for x in observed}):
                raise ValueError('different primary lock or retained observations')
            saved = primary.execute("SELECT slots,reason FROM checks WHERE id=? AND clock='shared'", (i,)).fetchone()
            np.testing.assert_array_equal(times, unpack(saved[0], SHAPE, '<i2'))
            np.testing.assert_array_equal(reason, unpack(saved[1], SHAPE, 'u1'))
        present = np.isin(np.arange(480), [s for s, _ in frames])
        db.execute('INSERT INTO locks VALUES (?,?,?,?,?,?,?,?,?)',
                   (i, schedule, *selected, pack(present, 'u1'), pack(times, '<i2'), pack(reason, 'u1')))
        db.executemany('INSERT INTO points VALUES (?,?,?,?,?,?,?,?,?,?)',
                       ((i, schedule, s, *v) for s, v in rows.items()))
        for j, (axis, m) in enumerate(ARMS):
            if schedule == 'common':
                saved = primary.execute("""SELECT delta,pairs,outside FROM trials WHERE id=?
                    AND clock='shared' AND axis=? AND shift=?""", (i, axis, m)).fetchone()
                np.testing.assert_array_equal(delta[j], unpack(saved[0], (DRAWS, 3, 2), '<f8'))
                np.testing.assert_array_equal(masks[j], unpack(saved[1], (DRAWS, 3), 'u1'))
                np.testing.assert_array_equal(~inside[j], unpack(saved[2], SHAPE, 'u1'))
            db.execute('INSERT INTO scores VALUES (?,?,?,?,?,?)',
                       (i, schedule, axis, m, pack(delta[j], '<f8'), pack(masks[j], 'u1')))


def run(a, db, stop):
    db.executescript(DDL)
    version = provenance()
    stamp = identifier(version)
    folder = a.archive.parent
    complete = json.loads(a.archive.read_bytes())
    proof = dict(complete['files'])
    if (len(proof) != 110 or complete['manifest'] != digest(folder/'manifest.json')
            or json.loads((folder/'manifest.json').read_bytes()) != version):
        raise ValueError('missing or incompatible completed archive')
    paths = {}
    for cohort, size in [('original', 29), ('new', 26)]:
        paths.update(verify_files(getattr(a, cohort).parent, cohort, version['paired'], size))
    if len(paths) != 110:
        raise ValueError('duplicate traces')
    with read(a.source) as primary, read(a.clock) as clock:
        prior = inherit(db, primary, 'report_projection_v1',
                        dict(arms=ARMS, clock='shared', cut=CUT, draws=DRAWS),
                        ('original', 'new', 'report_projection', 'report_projection_study',
                         'pixel_clock', 'turn_study'))
        if prior['hashes']['source'] != meta(db)['hashes']['clock']:
            raise ValueError('unmatched packet archive')
        primary.row_factory = sqlite3.Row
        for row in primary.execute('SELECT * FROM views ORDER BY id'):
            stop()
            data = inputs(a, paths, proof, stamp, row)
            replay(db, primary, clock, row, data)
    if paths or proof or db.execute('SELECT COUNT(*) FROM scores').fetchone()[0] != 110*2*len(ARMS):
        raise ValueError('incomplete replay comparison')


def difference(old, new):
    """Count support, warning transitions and score changes on paired four-report windows."""
    x, mask0 = old
    y, mask1 = new
    if mask0.shape != mask1.shape or x.shape != y.shape or x.shape != (*mask0.shape, 2):
        raise ValueError('different scheduled windows')
    a, b = np.linalg.norm(x, axis=-1), np.linalg.norm(y, axis=-1)
    first, second = np.isfinite(a), np.isfinite(b)
    for score, mask in ((first, mask0), (second, mask1)):
        if np.any((mask < 0) | (mask > 15)):
            raise ValueError('invalid report mask')
        if not np.array_equal(score, np.isin(mask, [k for k in range(16) if k.bit_count() >= 2])):
            raise ValueError('mask and window support disagree')
    both = first & second
    same = both & (mask0 == mask1)
    old_warn = first & (a >= CUT)
    new_warn = second & (b >= CUT)
    flip = new_warn != old_warn
    return dict(scheduled=a.size, common_usable=first.sum(), full_usable=second.sum(),
                common_warnings=old_warn.sum(), full_warnings=new_warn.sum(),
                support_lost=(first & ~second).sum(), support_gained=(second & ~first).sum(),
                warnings_lost_with_support=(old_warn & ~second).sum(),
                warnings_gained_with_support=(new_warn & ~first).sum(),
                both_usable=both.sum(), same_report_mask=same.sum(),
                changed_score=(same & (a != b)).sum(), added_same_mask=(same & flip & new_warn).sum(),
                cleared_same_mask=(same & flip & old_warn).sum(),
                added_changed_mask=(both & ~same & flip & new_warn).sum(),
                cleared_changed_mask=(both & ~same & flip & old_warn).sum())


def scores(db):
    for profile in PROFILES:
        for axis, m in ARMS:
            pairs = {False: [], True: []}
            for i, extra in db.execute('SELECT id,left_n>common FROM views WHERE profile=? ORDER BY id',
                                       (profile,)):
                results = []
                for key in ('common', 'full'):
                    data = db.execute("""SELECT delta,pairs FROM scores WHERE id=? AND
                        schedule=? AND axis=? AND shift=?""", (i, key, axis, m)).fetchone()
                    results.append((unpack(data[0], (DRAWS*3, 2), '<f8'), unpack(data[1], (DRAWS*3,), 'u1')))
                diff = difference(*results)
                if not extra:
                    for x, y in zip(*results, strict=True):
                        np.testing.assert_array_equal(x, y)
                pairs[bool(extra)].append(diff)
            for group, items in [('all', pairs[False]+pairs[True]), ('additional', pairs[True])]:
                if not items or group == 'all' and len(items) != 55:
                    raise ValueError('incomplete paired grid')
                yield dict(profile=profile, group=group, axis=axis, shift_m=m, recordings=len(items),
                           **{k: int(sum(v[k] for v in items)) for k in items[0]})


def summary(db):
    for profile in PROFILES:
        fields = ('common', 'left_n', 'right_n', 'b_failed', 'exact', 'archived', 'shared',
                  'added', 'removed', 'label_changes')
        sums = ','.join('sum('+name+')' for name in fields)
        n, extra, peak, *totals = db.execute(
            'SELECT count(*),sum(left_n>common),max(max_abs_px),'+sums+' FROM views WHERE profile=?',
            (profile,)).fetchone()
        result = dict(profile=profile, recordings=n, scheduled_frames=n*480, extra_recordings=extra,
                      **dict(zip(fields, totals, strict=True)), max_abs_px=peak)
        counts = dict(common_locks=0, full_locks=0, lock_status_changes=0, lock_id_changes=0,
                      prefix_count_changes=0, common_points=0, full_points=0, lost_points=0,
                      gained_points=0, changed_anchors=0, changed_observations=0, common_points_b_failed=0,
                      packet_slots_changed=0, packet_reasons_changed=0)
        for i, bad in db.execute('SELECT id,b_unregistered FROM views WHERE profile=?', (profile,)):
            a, b = db.execute("""SELECT track,status,top,second,slots,reason FROM locks
                                  WHERE id=? ORDER BY schedule""", (i,)).fetchall()
            counts['common_locks'] += int(a[0] is not None)
            counts['full_locks'] += int(b[0] is not None)
            counts['lock_status_changes'] += int(a[1] != b[1])
            counts['lock_id_changes'] += int(a[0] != b[0])
            counts['prefix_count_changes'] += int(a[2:4] != b[2:4])
            for j, dtype, field in [(4, '<i2', 'packet_slots_changed'), (5, 'u1', 'packet_reasons_changed')]:
                counts[field] += int(np.count_nonzero(unpack(a[j], SHAPE, dtype) != unpack(b[j], SHAPE, dtype)))
            x, y = ({r[0]: r[1:] for r in db.execute("""SELECT slot,ax,ay,cx,cy,width,height,label
                    FROM points WHERE id=? AND schedule=?""", (i, k))} for k in ('common', 'full'))
            counts['common_points'] += len(x)
            counts['full_points'] += len(y)
            counts['lost_points'] += len(x.keys()-y.keys())
            counts['gained_points'] += len(y.keys()-x.keys())
            counts['changed_anchors'] += sum(x[s][:2] != y[s][:2] for s in x.keys() & y.keys())
            counts['changed_observations'] += sum(x[s] != y[s] for s in x.keys() & y.keys())
            counts['common_points_b_failed'] += len(x.keys() & set(np.flatnonzero(unpack(bad, (480,), 'u1'))))
        yield dict(result, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    files = ('source', 'clock', 'original', 'new', 'archive')
    for key in (*files, 'inputs', 'extra', 'output', 'replay_csv', 'schedule_csv'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--until', type=datetime.fromisoformat, required=True)
    parser.add_argument('--stop-dir', type=Path, action='append', default=[])
    a = parser.parse_args()
    outputs = [a.schedule_csv, a.replay_csv]
    if len(set(p.resolve() for p in outputs)) != 2 or any(p.exists() or p.suffix != '.csv' for p in outputs):
        parser.error('two fresh CSV paths required')
    hashes = {k: getattr(a, k) for k in files}
    for k in ('report_projection', 'report_projection_study', 'pixel_clock', 'turn_study',
              'single_schedule', 'single_replay', 'paired_models', 'trial_archive', 'frozen_pairs'):
        hashes[k] = Path(__file__).with_name(k+'.py')
    hashes['optics'] = Path(__file__).resolve().parents[1]/'optics.py'
    result = []

    def build(db, stop):
        run(a, db, stop)
        result.extend([list(scores(db)), list(summary(db))])

    create(a, 'single_schedule_v1', hashes, build)
    for path, rows in zip(outputs, result, strict=True):
        write(path, rows)


if __name__ == '__main__':
    main()
