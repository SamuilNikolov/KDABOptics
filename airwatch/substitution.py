"""Controlled errors on replacement detections and a two-camera history check."""
import numpy as np

from .witness_gate import witness


def shifted(data, original_b, offset):
    """Move B replacements only, in registered image coordinates before association."""
    delta = np.asarray(offset, float)
    if delta.shape != (2,) or not np.isfinite(delta).all():
        raise ValueError('bad pixel offset')
    def adjust(d):
        if d['track'] == original_b:
            return d
        return dict(d, anchor_px=(np.asarray(d['anchor_px'])+delta).tolist(),
                    center_px=(np.asarray(d['center_px'])+delta).tolist())
    samples = [dict(slot=r['slot'], views=[r['views'][0], [adjust(d) for d in r['views'][1]]])
               for r in data['samples']]
    return dict(data, samples=samples)


def earlier_b(lens, slot, state, history):
    """Use the last 60 original matches before the proposal's fitting interval."""
    past = history[history[:, 0] < slot-60][-60:]
    if len(past) < 30 or np.ptp(past[:, 0]) < 30 or slot-past[-1, 0] > 300:
        return np.inf
    if ((past[:, 3] <= 0).any() or not np.isfinite(past).all()
            or (np.diff(past[:, 0]) <= 0).any()):
        raise ValueError('incompatible B measurements')
    point = state[0]+state[1]*((past[:, 0]-slot)/30.)[:, None]
    uv, ok = lens.project(point)
    if not ok.all():
        return np.inf
    return float(np.median(np.linalg.norm(uv-past[:, 1:3], axis=1)/past[:, 3]))


def scores(lenses, slot, state, a, b):
    check = witness(lenses[0], slot, state, a)
    return check, earlier_b(lenses[1], slot, state, b)
