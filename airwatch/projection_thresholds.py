"""Cross-seed projection cutoffs, paired profiles and passage-level sensitivity."""
import numpy as np


def train(controls, seed, held):
    """Exclude all passages and all camera variants of an aircraft together."""
    if controls.ndim != 2 or len(controls) != len(seed) or not np.any(seed == held):
        raise ValueError('invalid calibration panel')
    indices = np.flatnonzero(seed != held)
    if len(set(seed[indices])) != 4:
        raise ValueError('missing other seeds')
    values = controls[indices]
    finite = values[np.isfinite(values)]
    if not len(finite) or (finite < 0.).any():
        raise ValueError('invalid training score')
    return float(np.quantile(finite, .99, method='higher')), indices, len(finite)


def grouped(use, warnings, group):
    if (use.ndim != 2 or warnings.shape != use.shape or (warnings & ~use).any()
            or len(group) != len(use) or len(set(group)) < 2):
        raise ValueError('invalid grouping')
    per_pass = np.array([(use[group == p].mean(), warnings[group == p].mean())
                         for p in sorted(set(group))])
    values = np.vstack([per_pass.mean(0)] + [np.delete(per_pass, j, axis=0).mean(0)
                                             for j in range(len(per_pass))])
    coverage, yield_ = values.T
    rate = np.divide(yield_, coverage, out=np.full_like(coverage, np.nan), where=coverage > 0.)
    return np.column_stack((coverage, yield_, rate))


def qualify(levels, conditions, control):
    """Find the smallest measured level whose entire larger tail also qualifies."""
    if (len(levels) != len(conditions) or any(x <= 0 for x in levels)
            or any(a >= b for a, b in zip(levels, levels[1:]))):
        raise ValueError('expected rising displacement levels')
    if not np.isfinite(control) or control > .05:
        return None
    smallest = None
    for level, (coverage, response) in reversed(list(zip(levels, conditions))):
        if not (np.isfinite([coverage, response]).all() and coverage >= 2./3. and response >= .90):
            break
        smallest = level
    return smallest


def report_audit(flags, labels):
    """Only observations participating in a comparison enter its diagnostic."""
    if labels.shape != (*flags.shape, 4):
        raise ValueError('incompatible audit')
    mask = (flags[..., None] & np.array([1, 2, 4, 8])) != 0
    if np.any(mask & ((labels == 0) | (labels > 3))):
        raise ValueError('missing diagnostic on measured pair')
    suspect = np.any(mask & (labels != 1), -1)
    return (mask.sum(-1) >= 2) & suspect
