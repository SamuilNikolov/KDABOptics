"""Propagate the specified position covariance to two-component bearing fits."""
import numpy as np

from .projection_vector import quantile


RHO = .9**5
SIGMA = 3.
LIMIT = -2*np.log(.05)
RULES = ('ordinary', 'independent', 'generalized')
FIELDS = ('east_m', 'north_m', 'ee_m2', 'en_m2', 'nn_m2', 'parallel_sd_m', 'normal_sd_m', 'distance2')


def covariance(design, sigma=SIGMA, rho=RHO):
    """The time axis always contains every scheduled slot, including any gaps."""
    if (design.ndim != 3 or design.shape[-1] != 2 or not design.size
            or not np.isfinite(design).all() or not np.isfinite(sigma) or sigma <= 0 or not -1 < rho < 1):
        raise ValueError('bad covariance inputs')
    t = np.arange(design.shape[1])
    temporal = rho**np.abs(t[:, None]-t[None, :])
    return sigma**2*temporal*(design @ design.swapaxes(1, 2))


def solve(a, z, k):
    """Return vector and predicted covariance for full-rank designs."""
    u, s, vt = np.linalg.svd(a, full_matrices=False)
    n = np.any(a != 0, axis=-1).sum(-1)
    valid = (n >= 2) & (s[:, 1] > s[:, 0]*np.maximum(n, 2)*np.finfo(float).eps)
    gain = (vt[valid].swapaxes(1, 2)/s[valid, None, :]) @ u[valid].swapaxes(1, 2)
    est = np.full((len(a), 2), np.nan)
    var = np.full((len(a), 2, 2), np.nan)
    est[valid] = (gain @ z[valid, :, None])[..., 0]
    var[valid] = gain @ k[valid] @ gain.swapaxes(1, 2)
    return est, var


def compare(bearings, relative, use, axis):
    if (use.ndim != 2 or use.shape[1] < 2 or use.dtype.kind != 'b' or not use.size
            or bearings.shape != (*use.shape, 2) or relative.shape != bearings.shape
            or axis.shape != (len(use), 2) or not np.isfinite(relative[use]).all()
            or not np.allclose(np.linalg.norm(bearings[use], axis=-1), 1., atol=1e-10, rtol=0.)
            or not np.allclose(np.linalg.norm(axis[use.any(1)], axis=-1), 1., atol=1e-10, rtol=0.)):
        raise ValueError('bad bearing comparison')
    a = np.where(use[..., None], bearings[..., ::-1]*[1., -1.], 0.)
    z = (a*np.where(use[..., None], relative, 0.)).sum(-1)
    ident = np.broadcast_to(np.eye(use.shape[1]), (len(use), use.shape[1], use.shape[1]))
    k = covariance(a)
    # Pad the covariance with independent unit-variance entries on unused zero rows.
    lower = np.linalg.cholesky(k+ident*(~use)[..., None])
    white = np.linalg.solve(lower, np.concatenate((a, z[..., None]), axis=-1))
    candidates = (solve(a, z, k), solve(a, z, SIGMA**2*ident),
                  solve(white[..., :2], white[..., 2], ident))
    out = []
    for est, var in candidates:
        good = np.isfinite(est[:, 0])
        b = np.stack((axis, axis[:, ::-1]*[1., -1.]), axis=1)
        diag = np.diagonal(b @ var @ b.swapaxes(1, 2), axis1=1, axis2=2)
        d2 = np.full(len(use), np.nan)
        y = np.linalg.solve(np.linalg.cholesky(var[good]), est[good, :, None])
        d2[good] = np.square(y).sum((1, 2))
        out.append(np.column_stack((est, var[:, 0, 0], var[:, 0, 1], var[:, 1, 1], np.sqrt(diag), d2)))
    return np.stack(out, axis=1)


def summarize(profile, name, stage, masks, data, groups, seeds):
    if (masks.ndim != 3 or masks.shape[-1] != 3 or not masks.size
            or masks.dtype != np.uint8 or masks.max() > 15
            or data.shape != (*masks.shape[:2], len(RULES), len(FIELDS))
            or groups.shape != (len(masks),) or seeds.shape != groups.shape):
        raise ValueError('incompatible schedules')
    windows = ((masks[..., None] & [1, 2, 4, 8]) != 0).sum(-1) >= 2
    full = windows.all(-1)
    defined = np.isfinite(data).all(-1)
    if np.any(defined & ~full[..., None]) or np.any(defined != np.isfinite(data).any(-1)):
        raise ValueError('inconsistent fit support')
    keep = defined.all(-1)
    x = data[keep]
    errors = np.linalg.norm(x[..., :2], axis=-1)
    outside = x[..., -1] > LIMIT
    result = []
    for i, method in enumerate(RULES):
        delta = errors[:, i]-errors[:, 0]
        current, base = outside[:, i], outside[:, 0]
        row = dict(profile=profile, clock=name, stage=stage, method=method, histories=full.size,
                   empty=int((~windows.any(-1)).sum()), partial=int((windows.any(-1) & ~full).sum()),
                   complete=int(full.sum()), unavailable_fit=int((full & ~defined[..., i]).sum()),
                   paired=len(x), parallel_sd_m=quantile(x[:, i, 5]), perpendicular_sd_m=quantile(x[:, i, 6]),
                   outside=int(current.sum()), outside_pct=round(float(current.mean()*100), 6) if len(x) else None,
                   new=int((current & ~base).sum()), cleared=int((~current & base).sum()),
                   median_error_m=quantile(errors[:, i]), p90_error_m=quantile(errors[:, i], 90),
                   lower=int((delta < 0).sum()), tied=int((delta == 0).sum()), higher=int((delta > 0).sum()),
                   paired_change_m=quantile(delta))
        for label, ids in [('passage', groups), ('seed', seeds)]:
            group = np.broadcast_to(ids[:, None], keep.shape)[keep]
            remaining = [group != g for g in np.unique(ids) if (group != g).any()]
            row[label+'_omissions'] = len(remaining)
            for unit, vals in [('change_m', [quantile(delta[m]) for m in remaining]),
                               ('outside_pct', [round(float(100*current[m].mean()), 6) for m in remaining])]:
                row[label+'_min_'+unit] = min(vals, default=None)
                row[label+'_max_'+unit] = max(vals, default=None)
        result.append(row)
    return result
