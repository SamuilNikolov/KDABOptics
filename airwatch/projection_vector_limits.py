"""Diagnostic substitutions for a constant horizontal displacement fit on complete histories."""
import numpy as np

from .projection_vector import fit, quantile


STAGES = ('measured', 'exposure', 'epoch', 'noiseless')
COMPARISONS = ((0, 0), (0, 1), (0, 2), (1, 2), (2, 3))
FIELDS = ('east_m', 'north_m', 's_max', 's_min', 'parallel_m', 'perpendicular_m')


def unit(a):
    length = np.linalg.norm(a, axis=-1, keepdims=True)
    return np.divide(a, length, out=np.full_like(a, np.nan, dtype=float), where=length > 0)


def replay(mask, measured, exposure, reports, truth):
    """The simulator origin is used only for reference fits and the common scoring axes."""
    n = len(mask)
    if (not n or mask.shape != (n, 3) or mask.dtype != np.uint8 or mask.max() > 15
            or any(x.shape != (n, 12, 2) for x in (measured, exposure, reports, truth))
            or not np.isfinite(reports).all() or not np.isfinite(truth).all()):
        raise ValueError('bad control histories')
    included = (mask[..., None] & [1, 2, 4, 8]) != 0
    complete = (included.sum(-1) >= 2).all(-1)
    use = included.reshape(n, 12) & complete[:, None]
    epoch = unit(truth)
    axis = unit(np.where(use[..., None], epoch, 0.).sum(1))
    outputs = []
    for b, p in ((measured, reports), (exposure, reports), (epoch, reports), (epoch, truth)):
        valid = use & np.isfinite(b).all(-1)
        # Keep each fit on the original reports or withhold the entire fit.
        valid &= (valid == use).all(1)[:, None]
        z = b[..., 1]*p[..., 0]-b[..., 0]*p[..., 1]
        est = fit(b, z, valid)
        parallel = (axis*est[:, :2]).sum(-1)
        normal = axis[:, 1]*est[:, 0]-axis[:, 0]*est[:, 1]
        outputs.append(np.column_stack((est, parallel, normal)))
    data = np.stack(outputs, axis=1)
    zero = data[:, -1, :2]
    if np.any(np.linalg.norm(zero, axis=1) > 1e-6):
        raise ValueError('nonzero exact reconstruction')
    return data, axis


def summarize(profile, clock, masks, data, groups, seeds):
    if (masks.ndim != 3 or masks.shape[-1] != 3 or masks.dtype != np.uint8
            or not masks.size or masks.max() > 15 or groups.shape != (len(masks),)
            or seeds.shape != groups.shape or data.shape != (*masks.shape[:2], len(STAGES), len(FIELDS))):
        raise ValueError('incompatible panel')
    valid = ((masks[..., None] & [1, 2, 4, 8]) != 0).sum(-1) >= 2
    complete = valid.all(-1)
    if np.any(np.isfinite(data) & ~complete[..., None, None]):
        raise ValueError('fit on incomplete history')
    errors = np.linalg.norm(data[..., :2], axis=-1)
    possible = np.isfinite(errors)
    shared = possible.all(-1)
    rows = []
    for i, j in COMPARISONS:
        common = shared & np.isfinite(data[..., 4]).all(-1)
        x = data[..., j, :][common]
        a, b = errors[..., i][common], errors[..., j][common]
        cond = x[:, 2]/x[:, 3]
        delta = b-a
        parallel, normal = np.abs(x[:, 4]), np.abs(x[:, 5])
        available = np.isfinite(data[..., j, 2])
        row = dict(profile=profile, clock=clock, baseline=STAGES[i], stage=STAGES[j],
                   histories=complete.size, empty=int((~valid.any(-1)).sum()),
                   partial=int((valid.any(-1) & ~complete).sum()), complete=int(complete.sum()),
                   missing=int((complete & ~available).sum()), rank_loss=int((available & ~possible[..., j]).sum()),
                   defined=int(possible[..., j].sum()), shared_rank=int(shared.sum()),
                   no_axis=int((shared & ~common).sum()), common=len(b),
                   condition_median=quantile(cond), condition_p90=quantile(cond, 90),
                   error_median_m=quantile(b), error_p90_m=quantile(b, 90),
                   parallel_median_m=quantile(parallel), parallel_p90_m=quantile(parallel, 90),
                   perpendicular_median_m=quantile(normal), perpendicular_p90_m=quantile(normal, 90),
                   parallel_larger=None if STAGES[j] == 'noiseless' else int((parallel > normal).sum()),
                   lower=int((delta < 0).sum()), tied=int((delta == 0).sum()), higher=int((delta > 0).sum()),
                   paired_median_m=quantile(delta), paired_p10_m=quantile(delta, 10),
                   paired_p90_m=quantile(delta, 90))
        for label, ids in [('passage', groups), ('seed', seeds)]:
            group = np.broadcast_to(ids[:, None], common.shape)[common]
            gaps = [quantile(delta[group != g]) for g in np.unique(ids) if (group != g).any()]
            row[label+'_omissions'] = len(gaps)
            row[label+'_low_m'] = min(gaps, default=None)
            row[label+'_high_m'] = max(gaps, default=None)
        rows.append(row)
    return rows
