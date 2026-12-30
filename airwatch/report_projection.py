"""First-camera selection, time association and image-plane integrity statistics."""
from collections import Counter
from dataclasses import dataclass

import numpy as np

from .pixel_clock import RECEIPTS, windows

FPS = 30
LOCK = 60
MIN_COUNT = 15
MAX_GAP = .05
CUT = 5.
CODES = ('used', 'lost_report', 'no_clock', 'empty', 'short', 'ambiguous',
         'before_lock', 'no_match', 'outside_image')
LEVELS = (5, 10, 15, 20, 25, 40, 60, 100)
CASES = (('control', 0),) + tuple((axis, sign*m) for axis in ('along', 'right')
                                  for m in LEVELS for sign in (-1, 1))
CLOCKS = {'shared': ('same', 'shared'), 'receipt': ('same', 'raw'),
          'nominal': ('same', 'known'), 'late100': ('late100', 'shared')}


@dataclass
class Lock:
    track: int | None
    status: str
    count: int
    second: int


def select(frames):
    """Use a two-second prefix of camera A only. Inputs have no truth, radio or stereo data."""
    counts = Counter()
    for slot, objects in frames.items():
        if slot < 0:
            raise ValueError('negative exposure')
        if slot >= LOCK:
            continue
        tracks = [r['track'] for r in objects]
        if len(set(tracks)) != len(tracks):
            raise ValueError('duplicate detection from one track')
        counts.update(tracks)
    if not counts:
        return Lock(None, 'empty', 0, 0)
    key, n = counts.most_common(1)[0]
    second = counts.most_common(2)[1][1] if len(counts) > 1 else 0
    status = 'short' if n < MIN_COUNT else 'ambiguous' if n == second else 'used'
    return Lock(key if status == 'used' else None, status, n, second)


def match(lock, slots, age, kept):
    """Match the closest already captured exposure, without borrowing across the lock."""
    if (age.ndim != 2 or age.shape[1] != len(RECEIPTS) or kept.shape != age.shape
            or kept.dtype.kind != 'b' or (age < 0).any() or np.isinf(age).any()
            or slots.ndim != 1 or (np.diff(slots) <= 0).any() or (slots < LOCK).any()):
        raise ValueError('bad time axis')
    t = RECEIPTS-age
    code = np.select([~kept, ~np.isfinite(age), t < LOCK/FPS],
                     [1, 2, 6], default=CODES.index(lock.status)).astype('u1')
    index = np.full(t.shape, -1, dtype=int)
    if lock.track is None:
        return index, code
    if not len(slots):
        code[code == 0] = 7
        return index, code
    at = slots/FPS
    right = np.searchsorted(at, t)
    left = np.maximum(0, right-1)
    right = np.minimum(right, len(at)-1)
    gap = abs(at[left]-t)
    use_right = (abs(at[right]-t) < gap-1.e-10) & (at[right] <= RECEIPTS)
    j = np.where(use_right, right, left)
    good = (abs(at[j]-t) <= MAX_GAP+1.e-10) & (at[j] <= RECEIPTS)
    code[(code == 0) & ~good] = 7
    index[code == 0] = j[code == 0]
    return index, code


def inject(xyz, heading, cases=CASES):
    """Simulation side only. Positive cross-track points right in ENU coordinates."""
    if (xyz.shape[:-1] != heading.shape[:-1] or xyz.shape[-1] != 3 or heading.shape[-1] != 2
            or not np.allclose(np.linalg.norm(heading, axis=-1), 1.) or not np.isfinite(xyz).all()):
        raise ValueError('invalid simulated reports')
    right = np.stack((heading[..., 1], -heading[..., 0]), axis=-1)
    directions = {'along': heading, 'right': right, 'control': np.zeros_like(heading)}
    out = np.broadcast_to(xyz, (len(cases), *xyz.shape)).copy()
    for j, (axis, m) in enumerate(cases):
        out[j, ..., :2] += directions[axis]*m
    return out


def evaluate(lens, report, anchors, code):
    """Compare projected reports with observed pixels. No scoring annotations enter here."""
    if (lens.model != 1 or lens.f <= 0 or report.ndim != 4 or report.shape[1:-1] != code.shape
            or report.shape[-1] != 3 or anchors.shape != (*code.shape, 2)
            or not np.isfinite(anchors[code == 0]).all() or not np.isfinite(report).all()):
        raise ValueError('bad projection inputs')
    uv, inside = lens.project(report)
    delta = uv-anchors
    ok = inside & (code[None] == 0)
    q = len(report)*len(code)
    w = windows(delta.reshape(q, 12, 2), ok.reshape(q, 12))
    w = w.reshape(len(report), len(code), 3, 2)*1000./lens.f
    masks = (ok.reshape(len(report), len(code), 3, 4)*np.array([1, 2, 4, 8])).sum(-1).astype('u1')
    return w, masks, uv, inside


def distances(lens, projected, anchors, usable):
    """Pixel separation and actual angular separation in milliradians."""
    x = np.full((*usable.shape, 2), np.nan)
    a, b = projected[usable], anchors[usable]
    if len(a):
        u, own = lens.rays(a)
        v, observed = lens.rays(b)
        if not own.all() or not observed.all():
            raise ValueError('ray outside calibration')
        angle = np.arctan2(np.linalg.norm(np.cross(u, v), axis=1), (u*v).sum(1))
        x[usable] = np.column_stack((np.linalg.norm(a-b, axis=1), angle*1000.))
    return x
