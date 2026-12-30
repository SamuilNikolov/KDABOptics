"""Descriptive ceiling on raw displaced warnings for one common norm threshold."""
import numpy as np

from .report_projection import CASES, CUT, LEVELS


def boundary(control):
    """Exclude the first score whose inclusion would exceed the 5% control budget."""
    if control.dtype != np.float64 or np.isinf(control).any() or (control < 0.).any():
        raise ValueError('bad control scores')
    finite = control[np.isfinite(control)]
    n = len(finite)
    if not n:
        raise ValueError('no usable controls')
    budget = n//20
    rank = n-1-budget
    excluded = float(np.partition(finite, rank)[rank])
    warnings = int((finite > excluded).sum())
    tied = int((finite == excluded).sum())
    if not warnings <= budget < warnings+tied:
        raise ArithmeticError('cutoff does not exhaust attainable budget')
    return dict(boundary=excluded, controls=n, budget=budget, tied=tied, control_warnings=warnings)


def validate(score, mask):
    if (score.dtype != np.float64 or score.ndim != 2 or not score.size or score.shape != mask.shape
            or mask.dtype != np.uint8 or mask.max() > 15 or np.isinf(score).any() or (score < 0.).any()):
        raise ValueError('bad scores or membership')
    support = (mask & (mask-1)) != 0
    if not np.array_equal(support, np.isfinite(score)):
        raise ValueError('inconsistent support')


def compare(score, mask, base, baseline, edge):
    """One row per recording. A zero code always denotes an unavailable comparison."""
    validate(score, mask)
    validate(base, baseline)
    if base.shape != score.shape or not np.isfinite(edge) or edge < 0.:
        raise ValueError('inconsistent comparison')
    present = np.isfinite(score)
    before = np.isfinite(base)
    alert = score > edge
    original = base > edge
    matched = present & before & (mask == baseline)
    changed = present & before & ~matched
    new_use = present & ~before
    sched = score.size
    n, w = int(present.sum()), int(alert.sum())
    counts = dict(scheduled=sched, usable=n, warnings=w, fixed_warnings=int((score >= CUT).sum()),
                  lost_support=int((before & ~present).sum()), gained_support=int(new_use.sum()),
                  changed=int(changed.sum()), changed_warnings=int((changed & alert).sum()),
                  gained_support_warnings=int((new_use & alert).sum()),
                  paired=int(matched.sum()), quiet=int((matched & ~original).sum()),
                  gained=int((matched & ~original & alert).sum()), cleared=int((matched & original & ~alert).sum()),
                  coverage_pct=100*n/sched, yield_pct=100*w/sched, response_pct=100*w/n if n else None,
                  coverage_ok=int(3*n >= 2*sched), response_ok=int(n > 0 and 10*w >= 9*n))
    code = np.where(present, 1+alert, 0).astype('u1')
    return code, counts


def tail(rows):
    """Individual level and all greater tested levels, separately within direction."""
    result = {('control', 0): (None, None)}
    for axis in ('along', 'right'):
        for sign in (-1, 1):
            through = 1
            for m in reversed(LEVELS):
                key = axis, sign*m
                row = rows[key]
                here = row['coverage_ok'] * row['response_ok']
                through *= here
                result[key] = here, through
    return result


def summarize(profile, clock, panels):
    if (len(panels) != 10 or any(set(rows) != set(CASES) for rows in panels)):
        raise ValueError('need one original and nine whole-passage omissions')
    for axis, m in CASES:
        main, *omitted = [r[axis, m] for r in panels]
        out = dict(profile=profile, clock=clock, axis=axis, shift_m=m, **main)
        for field in ('boundary', 'coverage_pct', 'response_pct', 'yield_pct'):
            values = [r[field] for r in omitted if r[field] is not None]
            out['omit_min_'+field] = min(values, default=None)
            out['omit_max_'+field] = max(values, default=None)
        for field in ('coverage_ok', 'response_ok', 'level_ok', 'through_ok'):
            out['omissions_'+field] = (sum(r[field] for r in omitted) if main[field] is not None else None)
        out['omissions_with_support'] = sum(int(r['usable'] > 0) for r in omitted)
        yield {k: round(v, 6) if isinstance(v, float) and 'boundary' not in k else v for k, v in out.items()}
