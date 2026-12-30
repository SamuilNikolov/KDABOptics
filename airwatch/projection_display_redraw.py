"""Expected changes on resampling only the unshifted horizontal report errors."""
from math import erfc, sqrt

import numpy as np

from .projection_bearing import estimate
from .projection_display_uncertainty import STAGES, Z, rates, report_sd
from .projection_vector_limits import unit


FIELDS = ('signed_m', 'sd_m', 'noiseless_m', 'fresh_probability')


def outside(mean, sd):
    """Two normal tails outside the fixed zero-centered band, preserving missing pairs."""
    if (mean.shape != sd.shape or np.isinf(mean).any() or np.isinf(sd).any()
            or np.any(sd <= 0.) or np.any(np.isnan(mean) != np.isnan(sd))):
        raise ValueError('incompatible mean and uncertainty')
    out = np.full(sd.shape, np.nan)
    valid = np.isfinite(mean)
    def tail(x):
        return .5*(erfc((Z-x)/sqrt(2.))+erfc((Z+x)/sqrt(2.)))
    out[valid] = np.fromiter((tail(x) for x in mean[valid]/sd[valid]), dtype=float)
    return out


def replay(mask, measured, exposure, reports, noise, prior):
    if (mask.ndim != 2 or mask.shape[1] != 3 or not mask.size or prior.shape != (*mask.shape, 3, 3)
            or any(t.shape != (len(mask), 12, 2) for t in (measured, exposure, reports, noise))
            or not np.isfinite(noise).all() or not np.isfinite(reports).all()):
        raise ValueError('incompatible replay')
    shape = (*mask.shape, 4, 2)
    truth = reports-noise
    active = (mask[..., None] & [1, 2, 4, 8]) != 0
    count = np.maximum(1, active.sum(-1))
    result = []
    for j, frame in enumerate((measured, exposure, unit(truth))):
        directions = frame.reshape(shape)
        _, radial, signed = estimate(directions, reports.reshape(shape), mask)
        sd = report_sd(mask, directions)
        np.testing.assert_allclose(np.stack((signed, sd), -1), prior[..., j, :2], rtol=0., atol=1e-9)
        # Keep the original overall orientation. Only the magnitude enters the two-sided test.
        normals = np.where(active[..., None], directions[..., ::-1]*[1., -1.], 0.)
        def project(value):
            return np.sign(radial)*(value.reshape(shape)*normals).sum((-2, -1))/count
        center = project(truth)
        np.testing.assert_allclose(center, signed-project(noise), rtol=0., atol=1e-9)
        prob = outside(center, sd)
        result.append(np.stack((signed, sd, center, prob), -1))
    supported = count >= 2
    np.testing.assert_allclose(center[supported], 0., rtol=0., atol=1e-9)
    np.testing.assert_allclose(prob[supported], .05, rtol=0., atol=1e-12)
    return np.stack(result, -2)


def summarize(profile, clock, groups, code, data, keep, sample):
    if (code.ndim != 3 or data.shape != (*code.shape, 3, 4) or keep.shape != (len(code),)
            or groups.shape != keep.shape or keep.dtype != bool or not np.isin(code, (0, 1, 2)).all()
            or np.any(np.isfinite(data[code == 0])) or np.isinf(data).any()
            or not np.isfinite(data[code > 0]).all() or (data[..., 1] <= 0.).any()
            or (data[..., 3] < 0.).any() or (data[..., 3] > 1.).any()):
        raise ValueError('inconsistent support')
    for subset, condition in [('all', code > 0), ('warned', code == 2), ('quiet', code == 1)]:
        use = condition & keep[:, None, None]
        g = groups[np.nonzero(use)[0]]
        values = data[use]
        n = len(values)
        for j, stage in enumerate(STAGES):
            x, sd, _, p = values[:, j].T
            flag = abs(x) > Z*sd
            diff = rates(flag-p, g)
            yield dict(profile=profile, clock=clock, sample=sample, subset=subset, stage=stage,
                       scheduled=int(keep.sum()*code.shape[1]*code.shape[2]),
                       usable=int((code[keep] > 0).sum()), paired=n, outside=int(flag.sum()),
                       expected=round(float(p.sum()), 6),
                       expected_exit=round(float((1.-p[flag]).sum()), 6),
                       expected_entry=round(float(p[~flag].sum()), 6),
                       observed_pct=round(float(100*flag.mean()), 6) if n else None,
                       expected_pct=round(float(100*p.mean()), 6) if n else None,
                       contributing=diff['contributing'], difference_pp=diff['pooled_pct'],
                       equal_difference_pp=diff['equal_pct'], omit_min_pp=diff['omit_min_pct'],
                       omit_max_pp=diff['omit_max_pct'])
