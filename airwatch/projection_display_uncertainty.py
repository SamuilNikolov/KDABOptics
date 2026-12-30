"""Report-only variance for the lateral distance on the four scheduled receipts."""
from statistics import NormalDist

import numpy as np

from .projection_bearing import estimate
from .projection_vector_covariance import RHO, SIGMA, covariance
from .projection_vector_limits import unit


Z = NormalDist().inv_cdf(.975)
STAGES = ('measured', 'exposure', 'epoch')
METHODS = ('correlated', 'independent')
FIELDS = ('signed_m', 'sd_correlated_m', 'sd_independent_m')


def report_sd(mask, directions, rho=RHO):
    """Fixed bearing normals. Zero rows preserve the original receipt gaps."""
    if (mask.dtype != np.uint8 or not mask.size or mask.max() > 15
            or directions.shape != (*mask.shape, 4, 2)):
        raise ValueError('bad window data')
    present = (mask[..., None] & [1, 2, 4, 8]) != 0
    count = present.sum(-1)
    if not np.allclose(np.linalg.norm(directions[present], axis=-1), 1., atol=1e-10, rtol=0.):
        raise ValueError('missing or invalid bearing')
    normal = np.where(present[..., None], directions[..., ::-1]*[1., -1.], 0.)
    var = covariance(normal.reshape(-1, 4, 2), rho=rho).sum((1, 2)).reshape(mask.shape)
    return np.divide(np.sqrt(var), count, out=np.full(mask.shape, np.nan), where=count >= 2)


def replay(mask, measured, exposure, reports, noise):
    if (mask.ndim != 2 or mask.shape[1] != 3 or not mask.size
            or any(t.shape != (len(mask), 12, 2) for t in (measured, exposure, reports, noise))
            or not np.isfinite(noise).all() or not np.isfinite(reports).all()):
        raise ValueError('incompatible controls')
    shape = (*mask.shape, 4, 2)
    result = []
    for frame in (measured, exposure, unit(reports-noise)):
        directions = frame.reshape(shape)
        z, radial, signed = estimate(directions, reports.reshape(shape), mask)
        sd = report_sd(mask, directions)
        independent = report_sd(mask, directions, 0.)
        result.append(np.stack((signed, sd, independent), axis=-1))
    # At exact epochs the true relative position lies in the observed plane.
    projection = (directions[..., ::-1]*[1., -1.]*noise.reshape(shape)).sum(-1)
    active = (mask[..., None] & [1, 2, 4, 8]) != 0
    np.testing.assert_allclose(z[active], projection[active], rtol=0., atol=1e-9)
    expected = SIGMA/np.sqrt(np.maximum(1, active.sum(-1)))
    np.testing.assert_allclose(independent[active.sum(-1) >= 2], expected[active.sum(-1) >= 2],
                               atol=1e-9, rtol=0.)
    return np.stack(result, axis=-2)


def rates(observed, groups):
    means = [100.*observed[groups == g].mean() for g in np.unique(groups)]
    omit = [np.mean(means[:j]+means[j+1:]) for j in range(len(means))] if len(means) > 1 else []
    return dict(contributing=len(means), pooled_pct=round(float(100*observed.mean()), 6) if means else None,
                equal_pct=round(float(np.mean(means)), 6) if means else None,
                omit_min_pct=round(float(min(omit)), 6) if omit else None,
                omit_max_pct=round(float(max(omit)), 6) if omit else None)


def summarize(profile, clock, groups, code, data, keep, sample):
    if (code.ndim != 3 or data.shape != (*code.shape, 3, 3) or keep.shape != (len(code),)
            or groups.shape != keep.shape or keep.dtype != bool or not np.isin(code, (0, 1, 2)).all()
            or np.any(np.isfinite(data[code == 0])) or np.isinf(data).any()
            or not np.isfinite(data[code > 0]).all() or (data[code > 0][:, :, 1:] <= 0).any()):
        raise ValueError('inconsistent support')
    for subset, condition in [('all', code > 0), ('warned', code == 2), ('quiet', code == 1)]:
        use = condition & keep[:, None, None]
        g = groups[np.nonzero(use)[0]]
        values = data[use]
        flags = abs(values[:, :, :1]) > Z*values[:, :, 1:]
        n = len(values)
        for j, stage in enumerate(STAGES):
            for k, method in enumerate(METHODS):
                now, before = flags[:, j, k], flags[:, 0, k]
                correlated = flags[:, j, 0]
                yield dict(profile=profile, clock=clock, sample=sample, subset=subset, stage=stage, method=method,
                           scheduled=int(keep.sum()*code.shape[1]*code.shape[2]),
                           usable=int((code[keep] > 0).sum()), paired=n,
                           large=int((abs(values[:, j, 0]) >= 25).sum()),
                           median_half_width_m=round(float(Z*np.median(values[:, j, k+1])), 6) if n else None,
                           outside=int(now.sum()), left_outside=int((before & ~now).sum()),
                           entered_outside=int((now & ~before).sum()), lost_vs_correlated=int((correlated & ~now).sum()),
                           gained_vs_correlated=int((now & ~correlated).sum()), **rates(now, g))
