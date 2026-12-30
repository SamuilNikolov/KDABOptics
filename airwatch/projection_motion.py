"""An opening motion check for a single fixed camera and retrospective support counts."""
from dataclasses import dataclass

import numpy as np

from .report_projection import FPS, LOCK, MIN_COUNT, select


@dataclass(frozen=True)
class Motion:
    status: str
    seconds: float | None = None
    displacement: float | None = None
    residual: float | None = None
    width: float | None = None
    minimum: float | None = None


def screen(frames):
    """Assess only the winning track before the existing lock time. No reassignment."""
    lock = select(frames)
    if lock.track is None:
        return lock, Motion(lock.status), []
    samples = [(slot, *obj['anchor_px'], obj['width_px'])
               for slot in sorted(frames) if slot < LOCK for obj in frames[slot]
               if obj['track'] == lock.track]
    values = np.asarray(samples, float)
    if (values.shape != (lock.count, 4) or lock.count < MIN_COUNT or not np.isfinite(values).all()
            or (values[:, 3] <= 0.).any() or np.any(values[:, 0] % 1)):
        raise ValueError('bad prefix track')
    k = len(values)//3
    a, b = np.median(values[:k], axis=0), np.median(values[-k:], axis=0)
    seconds = (b[0]-a[0])/FPS
    direction = b[1:3]-a[1:3]
    prediction = a[1:3] + ((values[:, :1]-a[0])/(b[0]-a[0]))*direction
    spread = float(np.median(np.linalg.norm(values[:, 1:3]-prediction, axis=1)))
    distance = float(np.linalg.norm(direction))
    width = float(np.median(values[:, 3]))
    lower = max(4., width*.1, 3.*spread)
    state = 'brief' if seconds < .5 else 'weak' if distance < lower else 'kept'
    return lock, Motion(state, float(seconds), distance, spread, width, lower), samples


def affected_slots(mask, tags, slots, warned):
    """Distinct exposures with a proximity concern that participated in a warning."""
    if tags.shape != (*mask.shape, 4) or slots.shape != tags.shape or warned.shape != mask.shape:
        raise ValueError('bad exposure join')
    used = (mask[..., None] & np.array([1, 2, 4, 8])) != 0
    if ((used.sum(-1) < 2) & warned).any() or (used & (slots < LOCK)).any():
        raise ValueError('missing exposure')
    return np.unique(slots[used & warned[..., None] & (tags > 1)])
