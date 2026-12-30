"""Paired analytical view controls. Requires NumPy and no private flight assets."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .novel_motion import FPS, TIMES, point_camera, unit
from .pixel_clock import DRAWS, RECEIPTS, noise
from .report_projection import evaluate, inject
from .view_panel_stats import VIEWS, contrast, counts, paired


# Independent transcription of the ten paths in the fixed acquisition design.
# Each row gives bearing, horizontal speed and signed turn rate. The second
# block is receding. Flights five places apart share aircraft type.
PATHS = ((225, 32, -.28), (242, 40, .34), (253, 41, -.36), (262, 72, .20),
         (278, 74, -.24), (275, 35, .28), (260, 43, -.34), (218, 44, .36),
         (212, 75, -.20), (225, 77, .24))
CASES = (('control', 0), ('along', -25), ('along', 25), ('right', -25), ('right', 25))
CONDITIONS = ('geometry', 'known_epoch', 'nominal', 'late100', 'receipt')
SEED_OFFSET = 53600


class Pinhole:
    """Rectilinear projection in relative east, north and up coordinates."""
    model = 1
    f = 640./np.tan(np.deg2rad(16.5/2))

    def __init__(self, eye, path):
        self.eye = eye
        self.aim = point_camera(eye, path)
        h, p = np.deg2rad(self.aim)
        self.forward = np.array([np.sin(h)*np.cos(p), np.cos(h)*np.cos(p), np.sin(p)])
        self.right = np.array([np.cos(h), -np.sin(h), 0.])
        self.down = np.cross(self.forward, self.right)

    def project(self, xyz):
        d = xyz-self.eye
        z = d@self.forward
        xy = np.stack((d@self.right, d@self.down), axis=-1)
        uv = xy*(self.f/np.maximum(z, 1.e-10))[..., None]+[639.5, 359.5]
        return uv, (z > 0) & ((uv >= -.5) & (uv < [1279.5, 719.5])).all(axis=-1)


def geometry(i):
    """Origin is the horizontal midpoint of the pass at camera height."""
    if not 0 <= i < len(PATHS):
        raise ValueError('unknown flight index')
    azimuth, speed, rate = PATHS[i]
    distance = speed*43.
    sign = 1 if i % 4 in (0, 3) else -1
    near = azimuth+(31*sign if i % 2 else 0)
    course = near+sign*8+(180 if i < 5 else 0)
    # Integrate east and north velocities analytically about t=8 s.
    t = TIMES-8.
    omega = np.deg2rad(rate)
    h = np.deg2rad(course)
    east = speed*(np.cos(h)-np.cos(h+omega*t))/omega
    north = speed*(np.sin(h+omega*t)-np.sin(h))/omega
    up = distance*np.tan(np.deg2rad(3.75))+t*speed*(-.042 if i < 5 else .048)
    path = np.column_stack((east, north, up))
    eyes = [-np.r_[distance*unit(angle), 0.] for angle in (near, near-sign*31)]
    return path, [Pinhole(eye, path) for eye in eyes]


def interpolate(path, epoch):
    """Use the same piecewise linear motion between requested exposures."""
    if not np.isfinite(epoch).all() or epoch.min() < 0 or epoch.max() >= TIMES[-1]:
        raise ValueError('epoch outside trajectory')
    slot = epoch*FPS
    lo = np.floor(slot).astype(int)
    step = path[lo+1]-path[lo]
    direction = step[..., :2]/np.linalg.norm(step[..., :2], axis=-1, keepdims=True)
    return path[lo]+(slot-lo)[..., None]*step, direction


def trial(path, draws, condition):
    if condition not in CONDITIONS:
        raise ValueError('unknown timing condition')
    epoch = RECEIPTS-(.6 if condition == 'late100' else .5)-draws.jitter
    true, direction = interpolate(path, epoch)
    xyz = true if condition == 'geometry' else true+draws.noise[..., :3]
    reports = inject(xyz, direction, CASES)
    if condition in ('geometry', 'known_epoch'):
        optical = true
    else:
        frame = (RECEIPTS-(0. if condition == 'receipt' else .5))*FPS
        if not (frame == frame.astype(int)).all():
            raise ValueError('exact 30 Hz frame required')
        optical = np.broadcast_to(path[frame.astype(int)], true.shape)
    return reports, optical


def windows(i, condition):
    path, lenses = geometry(i)
    draws = noise(SEED_OFFSET+i)
    reports, optical = trial(path, draws, condition)
    items = []
    for lens in lenses:
        xy, visible = lens.project(optical)
        if not visible.all():
            raise ValueError('planned aircraft outside field')
        delta, masks, _, _ = evaluate(lens, reports, xy, (~draws.retained).astype('u1'))
        items.append((delta, masks))
    return tuple(np.stack(group, axis=1) for group in zip(*items))


def calculate():
    """Each flight has identical scheduled weight. No exposure or flight is discarded."""
    totals, contrasts = [], []
    for condition in CONDITIONS:
        frames = [windows(i, condition) for i in range(len(PATHS))]
        delta, masks = (np.stack(group, axis=1) for group in zip(*frames))
        if masks.shape != (len(CASES), len(PATHS), len(VIEWS), DRAWS, 3):
            raise ValueError('incomplete panel')
        for k, (axis, m) in enumerate(CASES):
            flags = paired(delta[0], masks[0], delta[k], masks[k])
            key = dict(condition=condition, axis=axis, shift_m=m)
            totals.extend(dict(key, **row) for row in counts(flags))
            if m:
                row, _ = contrast(flags, np.arange(len(PATHS)) % 5)
                contrasts.append(dict(key, **row))
    return {'view_geometry.csv': totals, 'view_geometry_contrast.csv': contrasts}


def check(directory, tables):
    for name, rows in tables.items():
        with (directory/name).open(encoding='utf8', newline='') as f:
            reader = csv.DictReader(f)
            expected = [{k: '' if v is None else str(v) for k, v in row.items()} for row in rows]
            if reader.fieldnames != list(rows[0]) or list(reader) != expected:
                raise ValueError('table differs from calculation: '+name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', type=Path, help='optional fresh directory for aggregate tables')
    args = parser.parse_args()
    directory = Path(__file__).resolve().parents[1]/'docs'/'metrics'
    tables = calculate()
    if args.write is not None:
        directory = args.write
        directory.mkdir(parents=True, exist_ok=False)
        for name, rows in tables.items():
            with (directory/name).open('x', encoding='utf8', newline='') as f:
                out = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
                out.writeheader()
                out.writerows(rows)
    check(directory, tables)
    print('Verified', sum(map(len, tables.values())), 'aggregate rows for the analytical panel.')


if __name__ == '__main__':
    main()
