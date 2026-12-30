"""One signed component of report displacement from a fixed-camera image bearing."""
import numpy as np


def horizontal(lens, xy):
    """Invert the recorded pinhole matrix. Missing slots have two NaNs."""
    if (lens.model != 1 or not np.isfinite(lens.f) or lens.f <= 0 or xy.shape[-1] != 2
            or not np.isfinite(lens.R).all() or not np.isfinite(lens.center).all()
            or np.isinf(xy).any() or np.any(np.isnan(xy[..., 0]) != np.isnan(xy[..., 1]))):
        raise ValueError('bad rectilinear image coordinates')
    d = (xy-lens.center)*[1., -1.]/lens.f
    xyz = np.concatenate((np.ones_like(d[..., :1]), d), axis=-1) @ np.linalg.inv(lens.R).T
    length = np.linalg.norm(xyz[..., :2], axis=-1, keepdims=True)
    return np.divide(xyz[..., :2], length, out=np.full_like(d, np.nan), where=length > 0)


def estimate(bearings, relative, mask):
    """One window per row. Positive is to the right for near-radial motion."""
    if (mask.dtype != np.uint8 or np.any(mask > 15)
            or bearings.shape != relative.shape or relative.shape != (*mask.shape, 4, 2)
            or not np.isfinite(relative).all() or np.isinf(bearings).any()
            or np.any(np.isnan(bearings[..., 0]) != np.isnan(bearings[..., 1]))):
        raise ValueError('bad four-receipt comparison')
    present = (mask[..., None] & [1, 2, 4, 8]) != 0
    count = present.sum(axis=-1)
    defined = np.isfinite(bearings[..., 0])
    if not np.allclose(np.linalg.norm(bearings[defined], axis=-1), 1., atol=1e-10, rtol=0.):
        raise ValueError('expected horizontal unit vectors')
    supported = (count >= 2) & (defined | ~present).all(axis=-1)
    z = bearings[..., 1]*relative[..., 0]-bearings[..., 0]*relative[..., 1]
    z = np.where(present, z, np.nan)
    start = present.argmax(axis=-1)
    end = 3-present[..., ::-1].argmax(axis=-1)
    def point(index):
        return np.take_along_axis(relative, index[..., None, None], axis=-2)[..., 0, :]
    total = np.where(present[..., None], bearings, 0.).sum(axis=-2)
    radial = ((point(end)-point(start))*total).sum(axis=-1)/np.maximum(1, count)
    radial = np.where(supported, radial, np.nan)
    signed = np.where(supported & (radial != 0),
                      np.sign(radial)*np.nansum(z, axis=-1)/np.maximum(1, count), np.nan)
    return z, radial, signed


def summarize(profile, clock, arm, groups, current, base):
    axis, shift = arm
    target = shift if axis == 'right' else 0
    mask, radial, values = current
    mask0, radial0, control = base
    valid = np.isfinite(values)
    paired = valid & np.isfinite(control) & (mask0 == mask)
    changed = values[paired]-control[paired]
    errors = values[valid]-target
    absolute = np.abs(errors)
    passage = np.broadcast_to(np.array(groups)[:, None, None], mask.shape)
    av = [np.mean(absolute[passage[valid] == p]) for p in np.unique(passage[valid])]
    omit = [np.mean(av[:i]+av[i+1:]) for i in range(len(av))] if len(av) >= 2 else []
    def summary(x, operation=np.median):
        return round(float(operation(x)), 6) if len(x) else None
    enough = ((mask[..., None] & [1, 2, 4, 8]) != 0).sum(axis=-1) >= 2
    if np.any(valid & ~enough):
        raise ValueError('estimate without pairs')
    return dict(profile=profile, clock=clock, axis=axis, shift_m=shift, scheduled=mask.size,
                supported=int(enough.sum()), usable=len(errors), receding=int((radial > 0).sum()),
                passages=len(set(groups)), contributing=len(av),
                correct_sign=int((values[valid]*target > 0).sum()) if target else None,
                median_estimate_m=summary(values[valid]), median_error_m=summary(errors),
                median_abs_m=summary(absolute), p90_abs_m=summary(absolute, lambda x: np.percentile(x, 90)),
                mae_m=summary(absolute, np.mean), equal_passage_mae_m=summary(av, np.mean),
                omit_min_m=summary(omit, min), omit_max_m=summary(omit, max),
                paired=len(changed), orientation_flips=int((radial[paired]*radial0[paired] < 0).sum()),
                median_change_m=summary(changed), median_change_abs_error_m=summary(abs(changed-target)))
