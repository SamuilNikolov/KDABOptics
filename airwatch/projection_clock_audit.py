"""Reconcile donor age estimates, assignments and exposure epochs. Publish only aggregates."""
import argparse
from contextlib import ExitStack, closing
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import median
import zlib

import numpy as np

from .lag_motion import METHODS, TICKS, TRAIN, align
from .pixel_clock import DRAWS, RECEIPTS, noise
from .report_projection import FPS, Lock, match


METRICS = Path(__file__).resolve().parents[1]/'docs/metrics/projection_clock_audit.csv'
SHAPE = (DRAWS, len(RECEIPTS))


def decode(blob, shape, dtype='<f8'):
    return np.frombuffer(zlib.decompress(blob), dtype).reshape(shape)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b):
    require(a.shape == b.shape and np.array_equal(a, b, equal_nan=True), 'timing archive mismatch')


def summarize(scope, values_ms):
    raw = np.asarray(values_ms, float).ravel()
    require(not np.isinf(raw).any(), 'infinite time')
    x = raw[np.isfinite(raw)]
    row = dict(scope=scope, scheduled=len(raw), measured=len(x), missing=len(raw)-len(x))
    for bound in (25, 100):
        row[f'within_{bound}ms'] = int((abs(x) <= bound + 1.e-8).sum())
    for name, fn in [('mean', np.mean), ('mae', lambda a: np.abs(a).mean()),
                     ('rms', lambda a: np.sqrt(np.mean(a*a))),
                     ('abs_p95', lambda a: np.quantile(abs(a), .95))]:
        row[name+'_ms'] = round(float(fn(x)), 6) if len(x) else None
    return row


def holdout(actors, target, ticks):
    """Reconstruct the pooled lag from individual turn choices, in 100 ms units."""
    groups = sorted(set(actors.values()) - {target})
    require(len(groups) == 4 and target in actors.values() and set(ticks) == set(actors),
            'expected a complete five-aircraft panel')
    ids = [[i for i in sorted(actors) if actors[i] == key] for key in groups]
    require(len(actors) == 10 and all(len(g) == 2 for g in ids), 'expected two turns each')
    by_aircraft = []
    for g in ids:
        a, b = [ticks[i] for i in g]
        by_aircraft.append(np.where(np.isnan(a), b, np.where(np.isnan(b), a, (a+b)/2)))
    pooled = []
    for row in zip(*by_aircraft, strict=True):
        available = [x for x in row if np.isfinite(x)]
        pooled.append(median(available) if len(available) >= 3 else np.nan)
    return ids, np.array(by_aircraft), np.array(pooled)


def recover(turns, motion, pool):
    actors = dict(turns.execute('SELECT id, aircraft FROM turns ORDER BY id'))
    ticks = {}
    for i in actors:
        state, = turns.execute("""SELECT state FROM trials WHERE id=? AND view='tele_uhd'
                                AND condition='pixel' AND method='curve4'""", (i,)).fetchone()
        observed, kept, choices = motion.execute("""SELECT observed, kept, choices FROM trials
            JOIN radio USING(id,path,offset_ticks,shift) JOIN noise USING(id)
            WHERE id=? AND path='turn' AND condition='pixel' AND fit='curve4'
            AND offset_ticks=5 AND shift='control'""", (i,)).fetchone()
        optical = decode(state, (6, 161, 2, 3), '<f4')[..., :2].astype(float)
        reported = decode(observed, (16, 12, 2, 2))[:, :TRAIN]
        mask = decode(kept, (16, 12), 'u1')[:, :TRAIN].astype(bool)
        fit = align(np.repeat(optical, 16, axis=0), np.tile(reported, (6, 1, 1, 1)),
                    np.tile(mask, (6, 1)))
        same(fit.choice, decode(choices, (DRAWS, len(METHODS)), 'i1'))
        selected = fit.choice[:, METHODS.index('joint')]
        ticks[i] = np.where(selected >= 0, TICKS[selected], np.nan)
    by_target = {}
    for i, key in actors.items():
        ids, groups, center = holdout(actors, key, ticks)
        donors, means, values, status = pool.execute("""SELECT donors,group_ticks,ticks,status
            FROM calibration WHERE id=? AND condition='pixel' AND method='joint'
            AND policy='median'""", (i,)).fetchone()
        require(ids == json.loads(donors), 'wrong donors')
        same(groups, decode(means, (4, DRAWS), '<f4'))
        same(center, decode(values, (DRAWS,)))
        same(np.isnan(center).astype(int), decode(status, (DRAWS,), 'u1'))
        by_target[key] = ids, center*.1
    return by_target


def assignments(clock, by_target):
    passages = {}
    keys = set()
    for i, target, donors, delay, jitter, kept in clock.execute(
            'SELECT id,aircraft,donors,common_s,jitter_s,kept FROM passages'):
        ids, expected = by_target[target]
        require(json.loads(donors) == ids, 'wrong transfer')
        same(expected, decode(delay, (DRAWS,)))
        age = np.broadcast_to(expected[:, None], SHAPE)
        for case in ('same', 'late100'):
            value, = clock.execute("""SELECT age_s FROM clocks WHERE passage=? AND
                scenario=? AND arm='shared'""", (i, case)).fetchone()
            same(age, decode(value, SHAPE))
        draws = noise(i)
        same(draws.jitter, decode(jitter, SHAPE))
        same(draws.retained, decode(kept, SHAPE, 'u1'))
        passages[i] = age, draws
        keys.add(target)
    require(len(passages) == 9 and keys == set(by_target), 'incomplete passage mapping')
    return passages


def components(age, jitter, exposure, receipt):
    """Positive total means the chosen exposure follows the represented epoch."""
    shift = .5-age
    selection = exposure-(receipt-age)
    error = exposure-(receipt-.5+jitter)
    older = exposure-(receipt-.6+jitter)
    require(np.allclose(error, shift-jitter+selection, rtol=0, atol=1.e-12)
            and np.allclose(older-error, .1, rtol=0, atol=1.e-12), 'inconsistent epochs')
    return dict(nominal_minus_estimated=shift, negative_epoch_jitter=-jitter,
                exposure_minus_requested=selection, exposure_minus_epoch=error,
                exposure_minus_older_epoch=older)


def inspect_matches(clock, projection, passages):
    mapping = dict(clock.execute("""SELECT id,passage FROM takes
                   WHERE rig='fixed' AND model='guarded'"""))
    require(len(mapping) == 55 and set(mapping.values()) == set(passages), 'missing views')
    replays, parts = [], {}
    for i, p, track, status, top, second in projection.execute(
            "SELECT id,passage,track,status,top,second FROM views WHERE profile='guarded'"):
        require(mapping.pop(i) == p, 'passage mismatch')
        age, draws = passages[p]
        replays.append(age[:, 0])
        slots = np.array([s for s, in projection.execute(
            'SELECT slot FROM observations WHERE id=? ORDER BY slot', (i,))], dtype=int)
        ix, code = match(Lock(track, status, top, second), slots, age, draws.retained)
        valid = ix >= 0
        selected = np.full(SHAPE, -1, int)
        selected[valid] = slots[ix[valid]]
        for setting in ('shared', 'late100'):
            frame, reason = projection.execute(
                'SELECT slots,reason FROM checks WHERE id=? AND clock=?', (i, setting)).fetchone()
            same(selected, decode(frame, SHAPE, '<i2'))
            same(code, decode(reason, SHAPE, 'u1'))
        result = components(age[valid], draws.jitter[valid], selected[valid]/FPS,
                            np.broadcast_to(RECEIPTS, SHAPE)[valid])
        for name, array in result.items():
            parts.setdefault(name, []).append(array)
    require(not mapping, 'incomplete matches')
    return replays, parts


def calculate(root):
    with ExitStack() as stack:
        hashes = {}

        def db(name, version, **parents):
            path = root/(name+'-v1.sqlite')
            con = stack.enter_context(closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)))
            meta = {k: json.loads(v) for k, v in con.execute('SELECT * FROM meta')}
            require(meta['study'] == version+'_v1' and
                    all(meta['hashes'][k] == hashes[p] for k, p in parents.items()), 'archive lineage')
            with path.open('rb') as f:
                hashes[name] = hashlib.file_digest(f, 'sha256').hexdigest()
            return con

        turns = db('turn', 'turn_study')
        motion = db('lag-motion', 'lag_motion', source='turn')
        pool = db('lag-pool', 'lag_pool', source='lag-motion', turns='turn')
        clock = db('pixel-clock', 'pixel_clock', turns='turn', pool='lag-pool')
        projection = db('report-projection', 'report_projection', source='pixel-clock')
        by_target = recover(turns, motion, pool)
        passages = assignments(clock, by_target)
        replays, parts = inspect_matches(clock, projection, passages)
    rows = []
    for label, delays in [('target_exclusion', [t for _, t in by_target.values()]),
                          ('passage_history', [a[:, 0] for a, _ in passages.values()]),
                          ('recording_replay', replays)]:
        rows.append(summarize(label, (np.concatenate(delays)-.5)*1000))
    rows.extend(summarize(k, np.concatenate(v)*1000) for k, v in parts.items())
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='optional fresh aggregate CSV')
    args = parser.parse_args()
    data = calculate(args.archives)
    if args.write:
        with args.write.open('x', newline='', encoding='utf8') as f:
            writer = csv.DictWriter(f, fieldnames=list(data[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)
    with (args.write or METRICS).open(encoding='utf8') as f:
        require(list(csv.DictReader(f)) == [
            {k: '' if v is None else str(v) for k, v in row.items()} for row in data], 'summary mismatch')
    print('Verified donor fits, transferred corrections, exposure choices and eight aggregate rows.')
