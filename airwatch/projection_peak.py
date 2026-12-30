"""Calibrate the maximum norm on original histories and score other target reports."""
import numpy as np

from .projection_common_encounter import FIELDS, paired, passage, pct, total
from .projection_common_threshold import boundary
from .projection_common_transfer import SHAPE
from .projection_repeats import ARMS, DRAWS, NAMES, REPEATS, spread


RULES = ('window', 'complete', 'available', 'other_passages')


def peak(x):
    if (x.shape[-1] != 3 or x.dtype != np.float64 or not x.size or np.isinf(x).any() or (x < 0.).any()):
        raise ValueError('invalid three-window control data')
    return np.fmax.reduce(x, axis=-1)


def fit(base, groups):
    """Only original shared-clock controls can enter. No repeat or displacement axis."""
    if base.shape != (len(groups), DRAWS, 3) or len(np.unique(groups)) < 2:
        raise ValueError('expected grouped original controls')
    maximum = peak(base)
    full = np.where(np.isfinite(base).all(-1), maximum, np.nan)
    results = {('window', 0): boundary(base), ('complete', 0): boundary(full),
               ('available', 0): boundary(maximum)}
    for g in np.unique(groups):
        results['other_passages', int(g)] = boundary(full[groups != g])
    return results


def decide(score, mask, limits):
    if (score.shape != SHAPE or score.shape != mask.shape or mask.dtype != np.uint8
            or mask.max() > 15 or np.any(np.isfinite(score) != ((mask & (mask-1)) != 0))
            or limits.shape != (len(RULES),) or not np.isfinite(limits).all() or (limits < 0.).any()):
        raise ValueError('bad window scores, masks or limits')
    maximum = peak(score)
    code = np.where(np.isfinite(score), 1+(score > limits[:, None, None, None, None]), 0).astype('u1')
    n = (code > 0).sum(-1)
    w = (code == 2).sum(-1)
    matching = (mask == mask[:1]).all(-1)
    use = (n == 3) & matching & (w[:, :1] == 0)
    use[:, 0] = n[:, 0] == 3
    event = maximum > limits[:, None, None, None]
    np.testing.assert_array_equal(w > 0, event)
    data = np.stack((n, w, use, use & event), axis=-1).astype('u1')
    return maximum, code, data


def measures(x, ref, groups):
    base = x[:, 0]
    n, w = base[..., 0], base[..., 1]
    result = {}
    scheduled = len(x)*DRAWS
    for case, valid in [('complete', n == 3), ('partial', (n > 0) & (n < 3)), ('available', n > 0)]:
        support = total(valid)
        warned = total(valid & (w > 0))
        if (support == 0).any():
            raise ValueError('empty control stratum')
        for k, v in dict(count=support, warnings=warned, pct=pct(warned, support), ok=20*warned <= support).items():
            result['control', case+'_'+k] = v
    result['control', 'empty'] = total(n == 0)
    count, mean = passage(base[..., 3], base[..., 2], groups)
    result['control', 'passages'] = count
    result['control', 'mean_complete_pct'] = mean
    for j, (axis, _) in enumerate(ARMS):
        if j:
            use, event = total(x[:, j, ..., 2]), total(x[:, j, ..., 3])
            result[axis, 'eligible'] = use
            result[axis, 'event'] = event
            result[axis, 'conditional_pct'] = pct(event, use)
            result[axis, 'yield_pct'] = 100.*event/scheduled
        for key, value in paired(x[:, j], ref[:, j], True).items():
            result[axis, key] = value
    return result


def summarize(records, groups, fitted):
    if (records.shape != (2, 55, len(RULES), *SHAPE[:-1], len(FIELDS)) or groups.shape != (55,)
            or len(np.unique(groups)) != 9):
        raise ValueError('incomplete panel')
    for age, clock in zip(records, NAMES, strict=True):
        for j, rule in enumerate(RULES):
            limits = [v['boundary'] for (key, _), v in fitted.items() if key == rule]
            for (axis, name), x in measures(age[:, j], age[:, 0], groups).items():
                yield dict(clock=clock, rule=rule, axis=axis, measure=name, scheduled=55*DRAWS, repeats=REPEATS,
                           min_boundary=min(limits), max_boundary=max(limits),
                           passed=int(x[1:].sum()) if x.dtype == bool else None, **spread(x.astype(float)))
