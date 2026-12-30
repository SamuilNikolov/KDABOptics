"""Signed camera-plane distances on the analytical two-view panel. No optical detector."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .pixel_clock import DRAWS, RECEIPTS, SEED, noise
from .projection_bearing import estimate, horizontal
from .view_geometry import (CASES, CONDITIONS, PATHS, SEED_OFFSET, VIEWS, check,
                            geometry, interpolate, trial, windows)


def azimuth(xy):
    return np.arctan2(xy[..., 0], xy[..., 1])


def audit(report, optical, course, eye, kept, mask, z, radial, signed):
    """Use horizontal positions directly for the check. This information is withheld from estimate."""
    shape = DRAWS, 3, 4
    use = kept.reshape(shape)
    bits = np.packbits(use, axis=-1, bitorder='little')[..., 0]
    np.testing.assert_array_equal(mask, np.broadcast_to(bits, mask.shape))
    count = use.sum(axis=-1)
    valid = count >= 2
    xy = (report[..., :2]-eye[:2]).reshape(len(CASES), *shape, 2)
    beta = azimuth(optical[..., :2]-eye[:2]).reshape(shape)
    phi = azimuth(xy)
    distance = np.hypot(*np.moveaxis(xy, -1, 0))*np.sin(phi-beta)
    np.testing.assert_allclose(z, np.where(use, distance, np.nan), rtol=0., atol=1e-8)

    # Determine approach from displacement and the circular mean of the observed azimuths.
    linear = xy.reshape(len(CASES), -1, 4, 2)
    ordered = np.sort(np.where(use, np.arange(4), 4).reshape(-1, 4), axis=1)
    indices = np.flatnonzero(valid.ravel())
    first = ordered[indices, 0]
    last = ordered[indices, count.ravel()[indices]-1]
    travel = linear[:, indices, last]-linear[:, indices, first]
    north = np.where(use, np.cos(beta), 0.).sum(axis=-1)/np.maximum(count, 1)
    east = np.where(use, np.sin(beta), 0.).sum(axis=-1)/np.maximum(count, 1)
    mean = np.arctan2(east, north)
    along = np.hypot(travel[..., 0], travel[..., 1])*np.hypot(east, north)[valid]
    projected = along*np.cos(azimuth(travel)-mean[valid])
    np.testing.assert_allclose(radial[:, valid], projected, rtol=0., atol=1e-8)
    expected = np.where(use, distance, 0.).sum(axis=-1)[:, valid]/count[valid]*np.sign(projected)
    expected[projected == 0] = np.nan
    np.testing.assert_allclose(signed[:, valid], expected, rtol=0., atol=1e-8)
    if not np.isnan(signed[:, ~valid]).all() or not np.isnan(radial[:, ~valid]).all():
        raise ValueError('estimate without support')

    # Forward and rightward offsets project with the sine and cosine of relative azimuth.
    angle = azimuth(course).reshape(shape)-beta
    for j, (axis, m) in enumerate(CASES):
        component = m*(np.sin(angle) if axis == 'along' else np.cos(angle))
        same = np.isfinite(signed[j]) & np.isfinite(signed[0]) & (radial[j]*radial[0] > 0)
        difference = (component*use).sum(axis=-1)[same]/count[same]*np.sign(radial[j, same])
        np.testing.assert_allclose(signed[j, same]-signed[0, same], difference, rtol=0., atol=1.e-8)
    return angle


def capture(i, condition):
    path, lenses = geometry(i)
    draws = noise(SEED_OFFSET+i)
    report, optical = trial(path, draws, condition)
    _, original = windows(i, condition)
    epoch = RECEIPTS-(.6 if condition == 'late100' else .5)-draws.jitter
    _, course = interpolate(path, epoch)
    result = []
    for j, lens in enumerate(lenses):
        pixels, inside = lens.project(optical)
        if not inside.all():
            raise ValueError('missing ideal observation')
        pinhole = SimpleNamespace(model=1, f=lens.f, R=np.stack([lens.forward, lens.right, -lens.down]),
                                  center=np.array([639.5, 359.5]))
        b = horizontal(pinhole, pixels)
        shape = len(CASES), DRAWS, 3, 4, 2
        xy = (report[..., :2]-lens.eye[:2]).reshape(shape)
        z, radial, signed = estimate(np.broadcast_to(b.reshape(shape[1:]), shape), xy, original[:, j])
        angle = audit(report, optical, course, lens.eye, draws.retained, original[:, j], z, radial, signed)
        result.append(dict(bearing=b, relative_angle_rad=angle, distance_m=z, radial_m=radial,
                           signed_m=signed, mask=original[:, j], eye_m=lens.eye))
    return dict(report_m=report, optical_m=optical, epoch_s=epoch, kept=draws.retained,
                **{k: np.stack([r[k] for r in result]) for k in result[0]})


def rounded(value):
    out = round(float(value), 6)
    return 0. if out == 0. else out


def describe(signed, radial, mask, j, target, intended):
    """Pooled summaries, one viewpoint and one treatment. Include both viewing sides."""
    x = signed[:, j]
    valid = np.isfinite(x)
    matched = valid & np.isfinite(signed[:, 0]) & (mask[:, j] == mask[:, 0])
    diff = x[matched]-signed[:, 0][matched]
    absolute = abs(x[valid]-target)
    if not len(diff):
        raise ValueError('no matched observations')
    return dict(scheduled=x.size, usable=len(absolute), paired=len(diff),
                receding=int((radial[:, j] > 0).sum()),
                wrong_orientation=int((valid & (np.sign(radial[:, j]) != intended[:, None, None])).sum()),
                orientation_flips=int(((radial[:, j]*radial[:, 0] < 0) & matched).sum()),
                correct_sign=int((x[valid]*target > 0.).sum()) if target else None,
                median_estimate_m=rounded(np.median(x[valid])), median_abs_m=rounded(np.median(absolute)),
                p90_abs_m=rounded(np.percentile(absolute, 90)), mae_m=rounded(np.mean(absolute)),
                median_change_m=rounded(np.median(diff)), median_abs_change_m=rounded(np.median(abs(diff))))


def difference(signed, mask, target, types):
    """Average within each path before taking the paired contrast or omitting a type."""
    if (signed.ndim != 4 or signed.shape[1] != 2 or mask.shape != signed.shape
            or types.shape != (len(signed),) or np.any(np.isinf(signed))):
        raise ValueError('bad paired design')
    common = np.isfinite(signed).all(axis=1) & (mask[:, 0] == mask[:, 1])
    per_path = common.sum(axis=(1, 2))
    support = per_path > 0
    change = np.diff(np.abs(signed-target), axis=1)[:, 0]
    usable = np.where(common, change, 0.).sum(axis=(1, 2))
    x = usable[support]/per_path[support]
    if len(np.unique(types[support])) < 2:
        raise ValueError('fewer than two supported types')
    # Ignore sub-nanometer arithmetic residuals for the diagnostic direction counts.
    row = dict(scheduled=common.size, matched=int(common.sum()), contributing=len(x),
               pooled_m=rounded(usable.sum()/common.sum()), equal_path_m=rounded(x.mean()),
               larger=int((x > 1e-9).sum()), smaller=int((x < -1e-9).sum()),
               tied=int((abs(x) <= 1e-9).sum()))
    for name, group in [('path', np.flatnonzero(support)), ('type', types[support])]:
        estimates = [x[group != i].mean() for i in np.unique(group)]
        row['omit_'+name+'_low_m'] = rounded(min(estimates))
        row['omit_'+name+'_high_m'] = rounded(max(estimates))
    return row


def calculate():
    records = [capture(i, c) for c in CONDITIONS for i in range(len(PATHS))]
    data = {k: np.stack([r[k] for r in records]).reshape(len(CONDITIONS), len(PATHS), *r0.shape)
            for k, r0 in records[0].items()}
    if data['signed_m'].shape != (5, 10, 2, 5, DRAWS, 3):
        raise ValueError('unexpected analytical schedule')
    types = np.arange(len(PATHS)) % 5
    intended = np.where(np.arange(len(PATHS)) < 5, -1, 1)
    modules = ['view_bearing', 'projection_bearing', 'view_geometry', 'view_panel_stats',
               'report_projection', 'pixel_clock', 'novel_motion']
    data.update(seed=SEED+SEED_OFFSET+np.arange(len(PATHS)), aircraft_group=types,
                flight_design=np.array(PATHS), orientation=intended, condition=np.array(CONDITIONS),
                view=np.array(VIEWS), axis=np.array([a for a, _ in CASES]), offset_m=np.array([d for _, d in CASES]),
                receipts_s=RECEIPTS, code=np.array(modules), numpy=np.__version__,
                code_sha256=np.array([sha256(Path(__file__).with_name(k+'.py').read_bytes()).hexdigest()
                                      for k in modules]))
    rows, contrasts = [], []
    for k, condition in enumerate(CONDITIONS):
        signed, radial, mask = [data[key][k] for key in ('signed_m', 'radial_m', 'mask')]
        for j, (axis, m) in enumerate(CASES):
            key = dict(condition=condition, axis=axis, shift_m=m)
            target = m if axis == 'right' else 0
            for v, view in enumerate(VIEWS):
                row = describe(signed[:, v], radial[:, v], mask[:, v], j, target, intended)
                rows.append(dict(key, view=view, **row))
            contrasts.append(dict(key, **difference(signed[:, :, j], mask[:, :, j], target, types)))
    return {'view_bearing.csv': rows, 'view_bearing_contrast.csv': contrasts}, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='fresh local directory for the raw archive and summaries')
    args = parser.parse_args()
    directory = Path(__file__).resolve().parents[1]/'docs'/'metrics'
    tables, data = calculate()
    if args.write:
        directory = args.write
        directory.mkdir(parents=True, exist_ok=False)
        archive = directory/'view-bearing.local.npz'
        with archive.open('xb') as f:
            np.savez_compressed(f, **data)
        with np.load(archive, allow_pickle=False) as copy:
            for name, x in data.items():
                np.testing.assert_array_equal(copy[name], x)
        for name, rows in tables.items():
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
    check(directory, tables)
    print('Verified', data['signed_m'].size, 'analytical windows and', sum(map(len, tables.values())), 'rows.')


if __name__ == '__main__':
    main()
