"""Report-only limits at exact measurement bearings on repeated warning selections."""
import numpy as np

from .projection_display_uncertainty import Z, report_sd
from .projection_repeats import DRAWS, NAMES, REPEATS, spread
from .projection_vector_limits import unit


SHAPE = (REPEATS+1, DRAWS, 3)
SUBSETS = ('all', 'warned', 'quiet', 'warned_minus_quiet')
FIELDS = ('absolute_m', 'sd_m')


def evaluate(mask, code, relative, noise):
    """The camera determines selection upstream. Exact rays enter only this diagnostic."""
    if (mask.shape != code.shape or mask.shape != SHAPE or not np.isin(code, (0, 1, 2)).all()
            or relative.shape != noise.shape or relative.shape != (SHAPE[0]*DRAWS, 12, 2)
            or not np.isfinite(relative).all() or not np.isfinite(noise).all()):
        raise ValueError('incompatible control histories')
    axes = (*mask.shape, 4, 2)
    directions = unit(relative-noise).reshape(axes)
    sd = report_sd(mask, directions)
    use = (mask[..., None] & [1, 2, 4, 8]) != 0
    count = use.sum(-1)
    if not np.array_equal(code > 0, count >= 2):
        raise ValueError('known bearings must preserve the original support')
    normals = np.where(use[..., None], directions[..., ::-1]*[1., -1.], 0.)
    distance = abs((normals*noise.reshape(axes)).sum((-1, -2)))
    value = np.divide(distance, count, out=np.full(mask.shape, np.nan), where=count >= 2)
    data = np.stack((value, sd), -1)
    exceed = value > Z*sd
    pairs = []
    for condition in (code > 0, code == 2, code == 1):
        pairs.append(np.stack([v.sum((1, 2)) for v in (condition, condition & exceed)]))
    return data, np.stack(pairs)


def metrics(view_counts, groups):
    """One proportion per complete panel. Match passage support before taking contrasts."""
    if (view_counts.shape != (len(groups), 3, 2, REPEATS+1) or view_counts.dtype.kind != 'i'
            or (view_counts < 0).any() or (view_counts[:, :, 1] > view_counts[:, :, 0]).any()
            or (view_counts[:, 0, 0] > DRAWS*3).any()
            or not np.array_equal(view_counts[:, 0], view_counts[:, 1]+view_counts[:, 2])):
        raise ValueError('inconsistent counts')
    result = {}
    totals = view_counts.sum(0)
    by_group = np.stack([view_counts[groups == g].sum(0) for g in np.unique(groups)])
    passage = np.divide(100.*by_group[:, :, 1], by_group[:, :, 0],
                        out=np.full_like(by_group[:, :, 1], np.nan, dtype=float), where=by_group[:, :, 0] > 0)
    if (totals[:, 0] == 0).any():
        raise ValueError('empty panel subset')
    rates = 100.*totals[:, 1]/totals[:, 0]
    for j, subset in enumerate(SUBSETS):
        if j < 3:
            result[subset, 'paired'] = totals[j, 0]
            result[subset, 'outside'] = totals[j, 1]
            pooled, values = rates[j], passage[:, j]
        else:
            pooled, values = rates[1]-rates[2], passage[:, 1]-passage[:, 2]
        n = np.isfinite(values).sum(0)
        if (n < 2).any():
            raise ValueError('need two contributing passages for omission analysis')
        total = np.nansum(values, axis=0)
        leave = (total-values)/(n-1)
        result[subset, 'passages'] = n
        result[subset, 'pooled'] = pooled
        result[subset, 'equal'] = total/n
        result[subset, 'omit_min'] = np.nanmin(leave, axis=0)
        result[subset, 'omit_max'] = np.nanmax(leave, axis=0)
    return result


def summarize(records, groups):
    if (records.shape != (2, 55, 3, 2, REPEATS+1) or groups.shape != (55,)
            or len(np.unique(groups)) != 9):
        raise ValueError('incomplete panel')
    base, late = [metrics(x, groups) for x in records]
    for subset, key in base:
        a, b = base[subset, key], late[subset, key]
        arms = [(NAMES[0], a), (NAMES[1], b)]
        # Never subtract the two extrema of potentially different omissions.
        if key in ('paired', 'outside', 'pooled') or (
                key == 'equal' and all((m[subset, 'passages'] == 9).all() for m in (base, late))):
            arms.append(('late_minus_shared', b-a))
        for clock, panel in arms:
            yield dict(clock=clock, subset=subset, measure=key, repeats=REPEATS, scheduled=55*DRAWS*3,
                       **spread(panel))
