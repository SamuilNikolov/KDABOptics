"""Paired localization error measured at a requested time and the true simulated position epoch."""
import numpy as np

from .projection_interpolate import KINDS, MODES


EPOCHS = ('query', 'measurement')
RULES = MODES[:3]
SUBSETS = {'exact': ('exact',), 'midpoint': ('midpoint',), 'other': ('other',),
           'interpolated': ('midpoint', 'other'), 'supported': ('exact', 'midpoint', 'other')}
EPS = 1e-9


def vectors(reference, anchors, focal):
    """Signed reference minus measured point in focal-length normalized units times 1,000."""
    if (reference.shape[0] != 2 or anchors.shape[0] != 3 or reference.shape[1:] != anchors.shape[1:]
            or reference.shape[-1] != 2 or not np.isfinite(reference).all() or np.isinf(anchors).any()
            or np.any(np.isnan(anchors[..., 0]) != np.isnan(anchors[..., 1]))
            or not np.isfinite(focal) or focal <= 0):
        raise ValueError('bad reference or optical point')
    return (reference[:, None]-anchors[None])*1000./focal


def stats(distance, baseline, valid, groups):
    """One vote per passage in the mean of within-passage differences, including zero changes."""
    if (distance.shape != baseline.shape or valid.shape != distance.shape or valid.dtype.kind != 'b'
            or valid.shape[0] != len(groups) or not valid.any()):
        raise ValueError('invalid support')
    x, y = distance[valid], baseline[valid]
    if not np.isfinite(x+y).all() or np.any(x < 0) or np.any(y < 0):
        raise ValueError('bad distance')
    diff = x-y
    changes = []
    for g in np.unique(groups):
        keep = valid[groups == g]
        if keep.any():
            changes.append((distance[groups == g][keep]-baseline[groups == g][keep]).mean())
    n = len(changes)
    omit = [(sum(changes)-v)/(n-1) for v in changes] if n > 1 else []
    return dict(n=len(x), median=float(np.median(x)), p90=float(np.quantile(x, .9)),
                mean=float(x.mean()), change=float(diff.mean()), improved=int((diff < -EPS).sum()),
                worse=int((diff > EPS).sum()), tied=int((np.abs(diff) <= EPS).sum()),
                passages=n, equal_change=float(np.mean(changes)),
                omit_low=min(omit, default=None), omit_high=max(omit, default=None))


def summarize(clock, errors, kind, inside, groups):
    if (kind.shape != (len(groups), 96, 12) or kind.dtype != np.uint8 or kind.max() >= len(KINDS)
            or inside.shape != (len(groups), 2, 96, 12) or inside.dtype.kind != 'b'
            or errors.shape != (len(groups), 2, 3, 96, 12, 2) or np.isinf(errors).any()):
        raise ValueError('incompatible localization study')
    support = np.isin(kind, [KINDS.index(x) for x in SUBSETS['supported']])
    only_nearest = kind == KINDS.index('fallback')
    if (np.any(np.isfinite(errors[:, :, 2]) != support[:, None, ..., None])
            or np.any(np.isfinite(errors[:, :, :2]) != (support | only_nearest)[:, None, None, ..., None])):
        raise ValueError('missing or surplus observations')
    distance = np.linalg.norm(errors, axis=-1)
    for subset, values in SUBSETS.items():
        valid = np.isin(kind, [KINDS.index(x) for x in values])
        for z, epoch in enumerate(EPOCHS):
            for r, rule in enumerate(RULES):
                yield dict(clock=clock, epoch=epoch, subset=subset, rule=rule, scheduled=kind.size,
                           strict=int(support.sum()), fallback_only=int(only_nearest.sum()),
                           outside=int((valid & ~inside[:, z]).sum()),
                           **stats(distance[:, z, r], distance[:, z, 0], valid, groups))
