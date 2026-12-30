"""Motion-only tie resolution on a fixed camera, using the original 60 exposure slots."""
from dataclasses import dataclass

import numpy as np

from .projection_prefix import leaders
from .report_projection import LOCK, MIN_COUNT, Lock, select


RULES = ('margin', 'maximum')
ENDPOINT = 5
MARGIN = 1.


@dataclass(frozen=True)
class Decision:
    original: Lock
    margin: Lock
    maximum: Lock
    shared: tuple
    scores: dict


def resolve(frames, focal):
    """Use only the displacement of anchors at common times in the optical prefix."""
    if not np.isfinite(focal) or focal <= 0.:
        raise ValueError('invalid calibration')
    first = select(frames)
    if first.status != 'ambiguous':
        return Decision(first, first, first, (), {})
    tied = leaders(frames, LOCK)
    shared = []
    data = {key: [] for key in tied}
    for t in range(LOCK):
        observed = {r['track']: r for r in frames.get(t, ()) if r['track'] in tied}
        if len(observed) == len(tied):
            shared.append(t)
            for key, r in observed.items():
                data[key].append(r['anchor_px'])
    if len(shared) < MIN_COUNT:
        return Decision(first, first, first, tuple(shared), {})
    scores = {}
    for key, anchors in data.items():
        xy = np.asarray(anchors, dtype=float)
        if xy.shape != (len(shared), 2) or not np.isfinite(xy).all():
            raise ValueError('invalid anchor at shared exposure')
        a, b = np.median(xy[:ENDPOINT], axis=0), np.median(xy[-ENDPOINT:], axis=0)
        scores[key] = float(np.linalg.norm(b-a)*1000./focal)
    ranked = sorted(scores, key=scores.get, reverse=True)
    gap = scores[ranked[0]]-scores[ranked[1]]
    win = Lock(ranked[0], 'used', first.count, first.second)
    return Decision(first, win if gap >= MARGIN else first, win if gap > 0 else first,
                    tuple(shared), scores)
