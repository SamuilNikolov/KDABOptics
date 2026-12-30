"""Spatial diagnostics on optically selected leaders before any report association."""
from collections import Counter
from itertools import combinations
import math

import numpy as np

from .projection_anchors import ARMS
from .projection_terms import paired
from .projection_wait import LOCK, MIN_COUNT, WAIT


FIRST = 45
MIN_NEAR = 8
LABELS = ('unselected', 'accepted_zero', 'accepted_one', 'tied_zero', 'tied_one', 'tied_multiple')
OFFSETS = (('control', 0), ('along', 25), ('right', 25))


def leaders(frames, end):
    """The endpoint is exclusive. No tie-breaking order is imposed."""
    if end not in (LOCK, WAIT):
        raise ValueError('unknown prefix length')
    freq = Counter()
    for slot, objects in frames.items():
        if slot >= end:
            continue
        tracks = {x['track'] for x in objects}
        if len(tracks) != len(objects) or slot < 0:
            raise ValueError('invalid prefix')
        freq.update(tracks)
    height = max(freq.values(), default=0)
    if height < MIN_COUNT*(end//LOCK):
        return set()
    return {key for key, count in freq.items() if count == height}


def overlap(a, b):
    """Separation in pixels, separation in larger box widths, area IoU."""
    x, y, w, h, ax, ay = a
    u, v, r, s, bx, by = b
    if min(w, h, r, s) <= 0 or not np.isfinite((a, b)).all():
        raise ValueError('invalid geometry')
    dx = max(0., min(w, r, (w+r)/2.-abs(x-u)))
    dy = max(0., min(h, s, (h+s)/2.-abs(y-v)))
    area = dx*dy
    d = math.hypot(ax-bx, ay-by)
    return d, d/max(w, r), area/(w*h+r*s-area)


def inspect(frames):
    first = leaders(frames, LOCK)
    later = leaders(frames, WAIT) if len(first) > 1 else set()
    positions, geometry = {}, []
    for t in range(LOCK):
        candidates = {}
        for o in frames.get(t, ()):
            if o['track'] in first:
                a = (*o['center_px'], o['width_px'], o['height_px'], *o['anchor_px'])
                if len(a) != 6 or min(a[2:4]) <= 0 or not np.isfinite(a).all():
                    raise ValueError('invalid leader')
                candidates[o['track']] = a
                positions[t, o['track']] = a
        pairs = [overlap(x, y) for x, y in combinations(candidates.values(), 2)]
        values = (None, None, None)
        if pairs:
            d, z, iou = zip(*pairs, strict=True)
            values = max(d), max(z), min(iou)
        geometry.append((t, int(t in frames), len(candidates), *values))
    return first, later, positions, geometry


def diagnose(first, later, positions, geometry, truth):
    """Truth is used retrospectively on the 15 slots covered by the simulator."""
    if truth.shape != (LOCK-FIRST, 2) or not np.isfinite(truth).all():
        raise ValueError('missing reference')
    near = Counter()
    annotation = {}
    for (t, key), (_, _, w, _, a, b) in positions.items():
        if t >= FIRST:
            error = math.dist((a, b), truth[t-FIRST])
            close = int(error < max(8., w/2.))
            annotation[t, key] = (error, close)
            near[key] += close
    good = sum(near[key] >= MIN_NEAR for key in first)
    tied = len(first) >= 2
    category = LABELS[3+min(good, 2) if tied else len(first)+good]
    joint = [r for r in geometry if r[2] >= 2]
    union = sum(r[2] > 0 for r in geometry)
    shared = sum(r[2] == len(first) and r[2] > 0 for r in geometry)
    stats = dict(leaders=len(first), two=int(len(first) == 2), more=int(len(first) > 2),
                 persistent=int(tied and later == first), retied=int(tied and len(later) > 1),
                 identical=int(tied and shared == union), available=sum(r[1] for r in geometry),
                 union=union, shared=shared, simultaneous=len(joint),
                 disjoint=sum(r[5] == 0. for r in joint), overlap_half=sum(r[5] >= .5 for r in joint),
                 qualifying=good, compared=len(annotation), near=sum(near.values()))
    return category, stats, annotation


def summarize(profile, data):
    groups = np.array([d[0] for d in data])
    seeds = np.array([d[1] for d in data])
    classes = np.array([d[2] for d in data])
    codes = np.stack([d[4] for d in data])
    if (not np.isin(classes, LABELS).all() or codes.shape != (len(data), len(ARMS), 96, 3)
            or not np.isin(codes, (0, 1, 2)).all()
            or np.any((codes != 0) != (codes[:, :1] != 0))):
        raise ValueError('incompatible evidence')
    control = codes[:, 0]
    for category in (*LABELS, 'accepted', 'tied', 'all'):
        use = np.array([category == 'all' or x == category or x.startswith(category+'_') for x in classes])
        counts = {k: sum(d[3][k] for d, yes in zip(data, use, strict=True) if yes) for k in data[0][3]}
        joint = [r for d, yes in zip(data, use, strict=True) if yes for r in d[5] if r[2] >= 2]
        for k, field in enumerate(('median_max_px', 'median_max_widths', 'median_min_iou'), 3):
            counts[field] = round(float(np.median([r[k] for r in joint])), 6) if joint else None
        keep = use[:, None, None]
        for axis, m in OFFSETS:
            j = ARMS.index((axis, m))
            outcome = (codes[:, j] == 2) & keep
            if m:
                outcome &= control == 1
            yield dict(profile=profile, clock='shared', category=category, axis=axis, shift_m=m,
                       recordings=int(use.sum()), represented=len(np.unique(groups[use])), **counts,
                       scheduled=int(use.sum())*288, panel=control.size,
                       usable=int(((control > 0) & keep).sum()), unshifted=int(((control == 2) & keep).sum()),
                       event=int(outcome.sum()), panel_pp=round(float(100.*outcome.mean()), 6),
                       **paired(np.zeros_like(outcome), outcome, groups, seeds))
