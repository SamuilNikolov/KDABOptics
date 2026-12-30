"""Standardize complete and partial warning rates to the same recording mix."""
import numpy as np

from .projection_repeats import DRAWS, REPEATS


FIELDS = ('complete', 'complete_warnings', 'partial', 'partial_warnings', 'empty')


def strata(code):
    if code.shape != (REPEATS+1, DRAWS, 3) or not np.isin(code, (0, 1, 2)).all():
        raise ValueError('bad window data')
    count = (code > 0).sum(-1)
    warned = (code == 2).any(-1)
    full, partial = count == 3, (count > 0) & (count < 3)
    return np.stack([m.sum(-1) for m in (full, full & warned, partial, partial & warned, count == 0)], -1)


def rate(n, d):
    return np.divide(100.*n, d, out=np.full(n.shape, np.nan), where=d > 0)


def metrics(data):
    if data.shape[1:] != (REPEATS+1, len(FIELDS)) or not len(data) or data.dtype.kind != 'i' or (data < 0).any():
        raise ValueError('bad recording counts')
    c, h, p, k, e = np.moveaxis(data, -1, 0)
    if np.any((h > c) | (k > p) | (c+p+e != DRAWS)):
        raise ValueError('invalid stratum totals')
    results = dict(zip(FIELDS, data.sum(0).T, strict=True))
    overlap = (p > 0) & (c > 0)
    views = overlap.sum(0)
    pairs = (p*overlap).sum(0)
    warning = (k*overlap).sum(0)
    paired_partial = rate(warning, pairs)
    paired_complete = rate((p*np.divide(h, c, out=np.zeros_like(c, float), where=overlap)).sum(0), pairs)
    difference = np.where(overlap, rate(k, p)-rate(h, c), 0.)
    results.update(complete_pct=rate(h.sum(0), c.sum(0)), partial_pct=rate(k.sum(0), p.sum(0)),
                   partial_minus_complete_pp=rate(k.sum(0), p.sum(0))-rate(h.sum(0), c.sum(0)),
                   common_recordings=views, common_partial=pairs, common_complete=(c*overlap).sum(0),
                   common_partial_warnings=warning, common_complete_warnings=(h*overlap).sum(0),
                   common_partial_pct=paired_partial, standardized_complete_pct=paired_complete,
                   standardized_difference_pp=paired_partial-paired_complete,
                   equal_difference_pp=np.divide(difference.sum(0), views, out=np.full(views.shape, np.nan),
                                                 where=views > 0))
    return results


def describe(x):
    y = x[1:][np.isfinite(x[1:])]
    def num(value):
        return round(float(value), 8) if np.isfinite(value) else None
    sd = y.std(ddof=1) if len(y) >= 2 else np.nan
    return dict(original=num(x[0]), defined=len(y), average=num(y.mean()) if len(y) else None, sd=num(sd),
                low=num(y.min()) if len(y) else None, high=num(y.max()) if len(y) else None,
                mcse=num(sd/np.sqrt(len(y))) if len(y) else None)


def summarize(clock, rule, data, omit):
    if data.shape != (55, REPEATS+1, 5) or omit.shape != (55,) or omit.dtype != bool or omit.sum() != 1:
        raise ValueError('expected one withheld recording')
    full = metrics(data)
    other = metrics(data[~omit])
    withheld = metrics(data[omit])
    for name in full:
        for sample, x in [('full', full[name]), ('without_recording', other[name]), ('change', other[name]-full[name])]:
            yield dict(clock=clock, rule=rule, sample=sample, measure=name, repeats=REPEATS, **describe(x))
    for field in ('partial', 'partial_warnings', 'complete', 'complete_warnings'):
        yield dict(clock=clock, rule=rule, sample='recording_share', measure=field+'_pct', repeats=REPEATS,
                   **describe(rate(withheld[field], full[field])))
