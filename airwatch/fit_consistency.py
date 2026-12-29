"""Quality checks for a causal optical line fit, using only measured 3D positions."""
from dataclasses import dataclass

import numpy as np

FEATURES = ('scatter', 'forecast', 'recent', 'split', 'combined')
LIMITS_M = (3., 5., 10.)
RULES = [('original', None)] + [(feature, limit) for feature in FEATURES for limit in LIMITS_M]


@dataclass(frozen=True)
class Quality:
    state: np.ndarray
    used: int
    scatter: float
    forecast: float
    recent: float
    split: float

    @property
    def combined(self):
        # Require both checks. Never drop a missing feature from the maximum.
        return float(np.maximum(self.scatter, self.forecast))

    def decision(self, feature, limit):
        if (feature, limit) not in RULES:
            raise ValueError('unknown rule')
        if feature == 'original':
            return 'keep'
        value = getattr(self, feature)
        if not np.isfinite(value):
            return 'short'
        return 'keep' if value <= limit else 'inconsistent'


def assess(times, points, now):
    """Use the same absolute timestamps as stereo_stream.causal, in seconds."""
    t = np.asarray(times, float) - now
    x = np.asarray(points, float)
    if (t.ndim != 1 or x.shape != (len(t), 3) or not np.isfinite(t).all()
            or not np.isfinite(x).all() or np.any(np.diff(t) <= 0.) or np.any(t > 1.e-8)):
        raise ValueError('finite, ascending history ending at or before the query required')
    active = t >= -2.
    t, x = t[active], x[active]
    if len(t) < 24 or t[0] > -1. or t[-1] < -.10:
        raise ValueError('expected a supported fit')
    design = np.column_stack((np.ones_like(t), t))
    state = np.linalg.lstsq(design, x, rcond=None)[0]
    residuals = np.linalg.norm(x - design @ state, axis=1)
    scatter = float(np.percentile(residuals, 90))

    def fit(mask, n, span):
        tt = t[mask]
        if len(tt) < n or tt[-1] - tt[0] < span - 1.e-8:
            return None
        return np.linalg.lstsq(design[mask], x[mask], rcond=None)[0]

    past = fit(t < -.5, 12, .75)
    last = t >= -.5
    forecast = np.nan
    if past is not None and last.sum() >= 5:
        forecast = float(np.median(np.linalg.norm(x[last] - design[last] @ past, axis=1)))
    previous = fit(t < -1., 8, .5)
    current = fit(t >= -1., 8, .5)
    recent = split = np.nan
    if current is not None:
        recent = float(np.linalg.norm(state[0] - current[0]))
        if previous is not None:
            split = float(np.linalg.norm(previous[0] - current[0]))
    return Quality(state, len(t), scatter, forecast, recent, split)
