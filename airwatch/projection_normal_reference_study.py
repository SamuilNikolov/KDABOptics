"""Recompute the first-warning targets and their signed contributions on the frozen recordings."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from . import projection_normal_control as control
from . import projection_reference_precision as precision
from .distinct_study import read as archive
from .field_scale import digest
from .pixel_clock import GRID, RECEIPTS
from .projection_frame_support_study import unpack
from .projection_normal import cutoff
from .projection_normal_reference import (ARMS, BINS, KEYS, MEASURES, NUMBERS, STATS, SUMMARY, TABLE,
                                          band, comparison, read, report, require)
from .projection_normal_study import measure
from .projection_vector_ellipse_study import decisions as ellipse_decisions
from .projection_vector_first_study import checked_archives, verify_slots
from .projection_vector_schedule_study import windows
from .projection_vector_sign_study import cases
from .report_projection import CASES, FPS
from .report_projection_study import packets
from .trial_archive import meta


def same(x, y):
    require(np.shape(x) == np.shape(y) and np.isfinite(x).all() and np.isfinite(y).all())
    require(np.allclose(x, y, atol=1e-8, rtol=0.))


def decompose(b, keep, measured, position, shift, epoch, exposure, noise):
    """The estimator has already run. All positions are relative to the camera."""
    require(keep.dtype == bool and keep.ndim == 2 and (keep.sum(1) >= 2).all())
    require(all(v.shape == (*keep.shape, 2) for v in (b, position, shift, epoch, exposure, noise)))
    require(measured.shape == (len(keep),))
    same(np.linalg.norm(b[keep], axis=1), np.ones(int(keep.sum())))
    same(position[keep], (epoch+noise+shift)[keep])
    normals = np.where(keep[..., None], b[..., ::-1]*[-1., 1.], 0.)
    length = np.linalg.norm(normals.sum(axis=1), axis=1)
    require((length > 0).all())

    def project(values):
        return (normals*np.where(keep[..., None], values, 0.)).sum(axis=(1, 2))/length

    same(measured, project(position))
    injected = project(shift)
    target = project(position-epoch)
    image = project(exposure)
    motion = project(epoch-exposure)
    perturbation = project(noise)
    e_shift, e_report = measured-injected, measured-target
    same(e_report, project(epoch))
    same(e_report, image+motion)
    same(e_shift, e_report+perturbation)
    return np.column_stack((e_shift, e_report, image, motion, perturbation, injected, target))


def location(path, t):
    require(path.shape == (len(GRID), 2) and np.isfinite(path).all())
    require(((GRID[0] <= t) & (t <= GRID[-1])).all())
    return np.stack([np.interp(t, GRID, v) for v in path.T], axis=-1)


def compare_tails(tails, ellipse):
    """Post hoc check of repeated use of the same imagery. Inputs refer to one recording."""
    events = set.intersection(*(set(ellipse[k]) for k in ('control', 'forward', 'right')))
    joined = set()
    for history in events:
        times = {ell[history] for ell in ellipse.values()}
        require(len(times) == 1)
        joined.add((history, times.pop()))
    require(all(tails[arm] == joined for arm in ARMS))
    return Counter(t for _, t in joined)


def precision_counts(counter, measurements, errors, ratios):
    """Keep a numerical guard band around every recorded comparison boundary."""
    require(measurements.shape == errors.shape == ratios.shape and measurements.ndim == 1)
    require((ratios > 0).all() and (ratios <= 1+1e-14).all())
    ratios = np.minimum(1., ratios)
    for budget in precision.BUDGETS:
        half = budget/(100*ratios)
        require((np.abs(np.abs(precision.LIMIT_M-np.abs(errors))-half) > 1e-8).all())
        require((np.abs(np.abs(measurements/2-errors)-half) > 1e-8).all())
    require((np.abs(measurements) > 1e-8).all())
    for d, e, q in zip(measurements, errors, ratios, strict=True):
        precision.record(counter, float(d), float(e), float(q))


def visit(dbs, radio, trajectory, view, passage, config, counts, samples, selection, margins):
    origin, blocks, vectors, bearings = dbs
    camera, = origin.execute('SELECT camera FROM views WHERE id=?', (view,)).fetchone()
    eye = np.asarray(json.loads(camera)['cameras']['cam0']['enu'][:2], dtype=float)
    points = np.array(trajectory.execute('SELECT t_s,e,north FROM targets WHERE config=? ORDER BY tick',
                                         (config,)).fetchall())
    same(points[:, 0], GRID)
    slots, raw = bearings.execute("SELECT slots,bearings FROM exposures WHERE id=? AND clock='shared'",
                                  (view,)).fetchone()
    slots = unpack(slots, '<i2', 96, 12)
    b = unpack(raw, '<f8', 96, 12, 2)
    _, kept, all_positions = packets(radio, passage, 'shared')
    original = all_positions[CASES.index(('control', 0)), ..., :2]
    jitter, noise = radio.execute('SELECT jitter_s,noise FROM passages WHERE id=?', (passage,)).fetchone()
    times = RECEIPTS-.5+unpack(jitter, '<f8', 96, 12)
    noise = unpack(noise, '<f8', 96, 12, 4)[..., :2]
    epoch = location(points[:, 1:], times)
    same(epoch, original-noise)
    clause = " WHERE id=? AND clock='shared' AND axis=? AND shift=?"
    lateral = {}
    tails, ellipse = {a: set() for a in ARMS}, {}
    unshifted = None
    for arm, (axis, m) in ARMS.items():
        key = view, axis, m
        masks, _, _ = cases(origin, blocks, vectors, view, axis, m)
        bits, raw = bearings.execute('SELECT mask,z_m FROM measurements'+clause, key).fetchone()
        require(np.array_equal(masks, unpack(bits, 'u1', 96, 3)))
        z = unpack(raw, '<f8', 96, 12)
        if not m:
            base = masks
            base_z = z
            keep = ((masks[..., None] & [1, 2, 4, 8]) > 0).reshape(96, 12)
            require(not (keep & ~kept).any())
            verify_slots(slots, keep)
            exposure = np.full_like(epoch, np.nan)
            exposure[keep] = location(points[:, 1:], slots[keep]/FPS)
        require(np.array_equal(masks, base) and np.array_equal(keep, np.isfinite(z)))
        delta, = origin.execute('SELECT delta FROM trials'+clause, key).fetchone()
        codes = windows(masks, unpack(delta, '<f8', 96, 3, 2))
        if arm == 'control':
            unshifted = codes
        decisions = list(measure(codes, b, z, keep))
        counts.update((arm, cutoff(s), '-', '-', '-', '-') for s in codes if 'W' not in s)
        pos = all_positions[CASES.index((axis, m)), ..., :2]
        shift = pos-original
        same(shift, np.broadcast_to(shift[:, :1], shift.shape))
        same(np.linalg.norm(shift, axis=2), np.full(keep.shape, abs(m)))
        if arm != 'left':
            fits = ellipse_decisions(codes, b, z, keep, base_z, shift[:, ::4], not m)
            flag = 'N' if m else 'X11'
            ellipse[arm] = {i: item[0] for i, item in enumerate(fits) if item[2].startswith(flag)}
        paired = []
        for j, at, (_, ratios, values) in decisions:
            s = (at, slice(None, 4*(j+1)))
            obs = decompose(b[s], keep[s], values[:, 0], pos[s]-eye, shift[s],
                            epoch[s]-eye, exposure[s]-eye, noise[s])
            precision_counts(margins[arm], values[:, 0], obs[:, 1], ratios)
            for history, record in zip(at, obs, strict=True):
                if abs(record[1]) > 5:
                    tails[arm].add((history, str(6+4*j)))
                bins = tuple(map(str, comparison(record[0], record[1], record[-1])))
                counts[arm, str(6+4*j), *bins] += 1
                if arm in control.ARMS:
                    # Attach the control only after measuring and scoring the displaced pairs.
                    timing = control.classify(unshifted[history], codes[history])
                    require(timing[0] == str(6+4*j))
                    selection[arm, *timing, *bins[:2]] += 1
            samples[arm].append(obs)
            paired.append(obs)
        if axis == 'right':
            lateral[arm] = ([cutoff(s) for s in codes], paired)
    right, left = lateral['right'], lateral['left']
    require(right[0] == left[0])
    for a, b_left in zip(right[1], left[1], strict=True):
        same(a[:, :5], b_left[:, :5])
        same(a[:, 5], -b_left[:, 5])
        same(a[:, 6]+b_left[:, 6], 2*a[:, 4])
    return compare_tails(tails, ellipse)


def statistics(samples):
    for arm in ARMS:
        data = np.concatenate(samples[arm])
        for name, x in zip(MEASURES, data.T, strict=True):
            bins = Counter(map(band, x))
            stats = np.median(x), np.median(abs(x)), np.quantile(abs(x), .9, method='linear')
            values = arm, name, len(x), *(f'{v:.9f}' for v in stats), *(bins[k] for k in BINS)
            yield dict(zip(STATS, values, strict=True))


def reconstruct(root):
    populations, samples = defaultdict(Counter), defaultdict(list)
    selections = defaultdict(Counter)
    margins = defaultdict(lambda: defaultdict(Counter))
    overlap = Counter()
    recordings = 0
    clock, path = root/'pixel-clock-v1.sqlite', root/'vectors-v1.sqlite'
    with (checked_archives(root) as (dbs, views, stop),
          archive(clock) as radio, archive(path) as trajectory):
        require(digest(clock) == meta(dbs[3])['hashes']['clock'] == meta(dbs[0])['hashes']['source'])
        require(digest(path) == meta(radio)['hashes']['vectors'] == meta(dbs[0])['hashes']['vectors'])
        for view, passage, config, _ in views:
            stop()
            joined = visit(dbs, radio, trajectory, view, passage, config, populations[passage], samples,
                           selections[passage], margins[passage])
            recordings += bool(joined)
            overlap.update(joined)
    cells = read('projection_vector_overlap')
    expected = Counter()
    for r in cells:
        if (r['control_fit'], r['forward_fit'], r['right_fit']) == ('out', 'below', 'below'):
            require(r['control_first'] == r['forward_first'] == r['right_first'])
            expected[r['control_first']] += int(r['encounters'])
    require(overlap == expected and recordings == sum(int(r['recordings']) for r in
                                                       read('projection_vector_overlap_groups')))
    print('Same report errors above 5 m and joint ellipse events, recordings and cutoffs', recordings, dict(overlap))
    positions = {(int(r['scheduled']), int(r['control_warn'])): i
                 for i, r in enumerate(read('projection_vector_ellipse_groups'), 1)}
    require(len(positions) == len(populations) == 9)
    rows, selected, limits = [], [], []
    for passage, c in populations.items():
        scheduled = sum(n for k, n in c.items() if k[0] == 'control')
        warned = sum(n for k, n in c.items() if k[0] == 'control' and k[1].isdigit())
        pos = positions[scheduled, warned]
        rows.extend(dict(zip(KEYS, (pos, *k), strict=True), encounters=n) for k, n in c.items())
        selected.extend(dict(zip(control.KEYS, (pos, *k), strict=True), encounters=n)
                        for k, n in selections[passage].items())
        limits.extend(precision.aggregate(pos, margins[passage]))
    rows.sort(key=lambda row: tuple(row[k] for k in KEYS))
    selected.sort(key=lambda row: tuple(row[k] for k in control.KEYS))
    limits.sort(key=lambda row: tuple(row[k] for k in precision.KEYS))
    return rows, list(statistics(samples)), selected, limits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--write', type=Path, help='fresh folder for four aggregate tables')
    args = parser.parse_args()
    outputs = reconstruct(args.archives)
    report(*outputs[:2])
    control.report(outputs[2])
    precision.report(outputs[3])
    if args.write:
        args.write.mkdir(exist_ok=False)
    for name, rows in zip((TABLE, SUMMARY, control.TABLE, precision.TABLE), outputs, strict=True):
        if args.write:
            with (args.write/(name+'.csv')).open('x', encoding='utf8', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
                writer.writeheader()
                writer.writerows(rows)
        else:
            for check, actual in zip(read(name), rows, strict=True):
                require(check.keys() == actual.keys())
                for key, v in actual.items():
                    if key in NUMBERS:
                        require(abs(float(check[key])-float(v)) <= 1e-8)
                    else:
                        require(check[key] == str(v))


if __name__ == '__main__':
    main()
