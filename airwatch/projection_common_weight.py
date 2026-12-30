"""Separate recording frequency from optical coverage in unshifted warning rates."""
from fractions import Fraction

import numpy as np

from .projection_repeats import DRAWS, REPEATS, spread


RATES = ('pooled_pct', 'scheduled_ratio_pct', 'passage_mean_pct')
EFFECTS = ('recording_count_pp', 'coverage_pp', 'difference_pp')
FIELDS = ('scheduled', 'usable', 'warnings', 'passages', *RATES, *EFFECTS)


def rates(counts, groups):
    """Use the same supported passages for all three summaries within a sample."""
    if (counts.shape != (len(groups), REPEATS+1, 2) or counts.dtype.kind != 'i'
            or (counts < 0).any() or (counts > 3*DRAWS).any() or (counts[..., 1] > counts[..., 0]).any()):
        raise ValueError('bad unshifted counts')
    ids = np.unique(groups)
    if len(ids) < 2:
        raise ValueError('too few passages')
    n = np.array([3*DRAWS*np.count_nonzero(groups == g) for g in ids])[:, None]
    u, w = np.stack([counts[groups == g].sum(0) for g in ids]).transpose(2, 0, 1)
    if not u.all():
        raise ValueError('passage with no usable windows')
    pooled = 100.*w.sum(0)/u.sum(0)
    ratio = 100.*(w/n).sum(0)/(u/n).sum(0)
    mean = 100.*(w/u).mean(0)
    # Set exact ties to five before comparing rates across sampling schemes.
    for j in np.flatnonzero(abs(ratio-5.) < 1e-10):
        if sum(Fraction(int(x), int(y)) for x, y in zip(20*w[:, j]-u[:, j], n[:, 0])) == 0:
            ratio[j] = 5.
    for j in np.flatnonzero(abs(mean-5.) < 1e-10):
        if sum(Fraction(int(x), int(y)) for x, y in zip(20*w[:, j]-u[:, j], u[:, j])) == 0:
            mean[j] = 5.
    return np.stack((np.full_like(pooled, n.sum()), u.sum(0), w.sum(0), np.full_like(pooled, len(ids)),
                     pooled, ratio, mean, ratio-pooled, mean-ratio, mean-pooled))


def samples(counts, groups, exclude):
    if (groups.shape != (55,) or len(np.unique(groups)) != 9 or exclude.dtype != bool
            or exclude.shape != groups.shape or exclude.sum() != 1):
        raise ValueError('bad recording or passage selection')
    return np.stack([rates(counts, groups), rates(counts[~exclude], groups[~exclude])]
                    +[rates(counts[groups != g], groups[groups != g]) for g in np.unique(groups)])


def summarize(clock, rule, values):
    if values.shape != (11, len(FIELDS), REPEATS+1) or not np.isfinite(values).all():
        raise ValueError('bad omission data')
    for j, field in enumerate(FIELDS):
        main, withheld, *removed = values[:, j]
        series = [('full', main), ('without_recording', withheld), ('change', withheld-main)]
        if field in RATES+EFFECTS:
            series.extend([('omit_min', np.min(removed, 0)), ('omit_max', np.max(removed, 0))])
        for sample, x in series:
            passed = int((x[1:] <= 5.).sum()) if field in RATES and sample != 'change' else None
            yield dict(clock=clock, rule=rule, sample=sample, measure=field, repeats=REPEATS,
                       passed=passed, **spread(x))
