"""Classify stereo acquisition losses separately from post-fit scoring flags."""
import numpy as np

from .live_delivery import select_motion
from .live_group_audit import replay
from .moving_audit import px

HZ = 30
N = 480
REASONS = ('no_image', 'outside', 'registration', 'neither', 'no_a', 'no_b',
           'other_a', 'rejected', 'other_b', 'wrong_pair', 'locked')
STATES = ('before_lock', 'no_image', 'sparse', 'rejected', 'supported')


def transformed(uv, matrices, width, height):
    """Check the actual pixel canvas after a synthetic camera warp."""
    if (uv.shape != (len(matrices), 2) or matrices.shape != (len(uv), 3, 3)
            or not np.isfinite(matrices).all() or not np.isfinite(uv).all()):
        raise ValueError('misaligned camera records')
    p = np.column_stack((uv, np.ones(len(uv))))
    x, y, z = np.einsum('nij,nj->ni', matrices, p).T
    return ((z > 0.) & (x >= -.5*z) & (x < (width-.5)*z)
            & (y >= -.5*z) & (y < (height-.5)*z))


def reason(present, inside, ready, a, b, selected_a, candidate, selected_b, near):
    if not present:
        return 'no_image'
    if not inside:
        return 'outside'
    if not ready:
        return 'registration'
    if not a or not b:
        return 'neither' if not (a or b) else 'no_a' if not a else 'no_b'
    if not selected_a:
        return 'other_a'
    if candidate is None:
        return 'rejected'
    if candidate != selected_b:
        return 'other_b'
    return 'locked' if near else 'wrong_pair'


def capture(data):
    """Keep only detector outputs and camera geometry, excluding the injected motion."""
    clean = dict(summary={'edge': data['summary']['edge']}, cameras=data['cameras'],
                 samples=[dict(slot=r['slot'], views=r['views']) for r in data['samples']])
    group, traces = replay(clean)
    key, first = select_motion(traces)
    if key is None:
        raise ValueError('expected the original designation')
    a, b = group.lenses
    selected = {s['slot']: d for s in clean['samples'] for d in s['views'][0] if d['track'] == key[0]}
    src = a, [(s/HZ, d) for s, d in selected.items()], {}
    dst = b, [], dict(samples=[dict(slot=r['slot'], detections=r['views'][1]) for r in clean['samples']])
    matches = px.matched(src, dst)[1]
    slots = [round(t*HZ) for t, _ in matches]
    u = a.rays([selected[s]['anchor_px'] for s in slots])[0]
    v = b.rays([r['anchor_px'] for _, r in matches])[0]
    hits = px.pair.intersect(a.eye, u, b.eye, v)
    if not hits.valid.all() or len(set(slots)) != len(slots):
        raise ValueError('invalid stereo matches')
    cand = {s: (r['track'], *pos.tolist()) for s, (_, r), pos in zip(slots, matches, hits.midpoint, strict=True)}
    locked = {s for s, _, _ in group.tracks[key].matches}
    if locked != {s for s, c in cand.items() if c[0] == key[1] and s >= group.tracks[key].lock_slot-60}:
        raise ValueError('inconsistent selected pairs')
    supported = {s for s, r in traces[key].items() if s >= first and r['prediction'] is not None}
    # Other associations are final only after the last initial vote at slot 180.
    peers = {j for i, j in group.tracks if i != key[0]}
    return group.lenses, key, first, selected, cand, locked, supported, peers


def annotate(data, lenses, shot):
    """Only the scorer sees the simulated trajectory, identity and injected transforms."""
    fleet, start, actor, position, _ = px.reference(shot)
    points = position(start+np.arange(N)/HZ)
    nearby = []
    inside = np.ones(N, bool)
    for eye, lens in enumerate(lenses):
        uv, valid = lens.project(points)
        inside &= valid
        if eye == 1:
            matrices = np.tile(np.eye(3), (N, 1, 1))
            for row in data['samples']:
                if 'applied' in row:
                    matrices[row['slot']] = row['applied']
            inside &= transformed(uv, matrices, lens.w, lens.h)
        detections = [(s['slot']/HZ, r) for s in data['samples'] for r in s['views'][eye]]
        good = px.proximity((lens, detections, {}), fleet, start, actor)
        nearby.append({(round(t*HZ), r['track']) for (t, r), ok in zip(detections, good, strict=True) if ok})
    return inside, nearby
