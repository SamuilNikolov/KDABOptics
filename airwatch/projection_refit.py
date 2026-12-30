"""Hold out all recordings of an aircraft together for motion-screened calibration."""
from dataclasses import dataclass

import numpy as np

from .projection_thresholds import grouped

OUTCOMES = ('screened_out', 'no_score', 'no_calibration', 'quiet', 'warning')


@dataclass(frozen=True)
class Fold:
    indices: tuple[int, ...]
    n_seeds: int
    n_scores: int
    cut: float | None


def calibrate(scores, seeds, held, allowed, require_four=True):
    """Only non-held recordings with at least one usable control can contribute."""
    if (scores.ndim != 2 or seeds.shape != (len(scores),) or allowed.shape != seeds.shape
            or allowed.dtype.kind != 'b' or held not in seeds or len(set(seeds)) != 5):
        raise ValueError('incompatible training panel')
    possible = np.flatnonzero(allowed & (seeds != held))
    training = scores[possible]
    if np.isinf(training).any() or (training < 0.).any():
        raise ValueError('invalid control score')
    valid = np.isfinite(training)
    ids = possible[valid.any(axis=1)]
    n_seeds = len(set(seeds[ids]))
    values = training[valid]
    cut = None
    if len(values) and (not require_four or n_seeds == 4):
        cut = float(np.quantile(values, .99, method='higher'))
    return Fold(tuple(map(int, ids)), n_seeds, len(values), cut)


def omissions(scores, seeds, held, allowed, fit):
    """Leave a single contributing recording out, holding back the same test seed."""
    for index in fit.indices:
        subset = allowed.copy()
        subset[index] = False
        yield index, calibrate(scores, seeds, held, subset)


def classify(scores, cuts, accepted):
    if (scores.ndim != 2 or cuts.shape != (len(scores),) or accepted.shape != cuts.shape
            or accepted.dtype.kind != 'b' or np.isinf(scores).any() or np.isinf(cuts).any()
            or (cuts < 0.).any() or (scores < 0.).any()):
        raise ValueError('invalid decision inputs')
    return np.select([~accepted[:, None], np.isnan(scores), np.isnan(cuts[:, None]),
                      scores >= cuts[:, None]], [0, 1, 2, 4], default=3).astype('u1')


def compare(state, base, mask, nominal_mask, original, passages):
    """Separate changing a reported position from changing only the cutoff."""
    if (state.ndim != 2 or any(x.shape != state.shape for x in (base, mask, nominal_mask, original))
            or any(((x < 0) | (x >= len(OUTCOMES))).any() for x in (state, base, original))):
        raise ValueError('incompatible decisions')
    available = state >= 3
    warned = state == 4
    aligned = available & (base >= 3) & (mask == nominal_mask)
    common = available & (original >= 3)
    data = dict(scheduled=state.size, screened_out=int((state == 0).sum()), no_score=int((state == 1).sum()),
                no_calibration=int((state == 2).sum()), available=int(available.sum()), warnings=int(warned.sum()),
                paired=int(aligned.sum()), gained=int((aligned & warned & (base == 3)).sum()),
                cleared=int((aligned & ~warned & (base == 4)).sum()), common=int(common.sum()),
                refit_added=int((common & warned & (original == 3)).sum()),
                refit_removed=int((common & ~warned & (original == 4)).sum()))
    data['coverage'] = data['available']/data['scheduled']
    data['yield'] = data['warnings']/data['scheduled']
    data['response'] = data['warnings']/data['available'] if data['available'] else None
    measures = grouped(available, warned, passages)
    for name, value in zip(('coverage', 'yield', 'response'), measures[0], strict=True):
        data['balanced_'+name] = float(value) if np.isfinite(value) else None
    return data
