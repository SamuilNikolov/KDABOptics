"""First-warning sensitivity to a common change in requested image time."""
import numpy as np

from .projection_interval import BANDS, RATE, WIDE
from .projection_onset import ARMS, STATUS
from .projection_terms import paired


CASES = tuple(x for x in ARMS if x[2] in (0, 25))
HORIZONS = (4, 8)
REASONS = ('baseline', 'already', 'update', 'warning', 'control', 'mask')


def deadline(status, first, update, horizon, control):
    """Recensor the original first response. Codes 0 to 5 describe failures in priority order."""
    if (status.shape != first.shape or status.shape != update.shape or horizon not in HORIZONS
            or any(t.dtype != np.uint8 for t in (status, first, update))
            or np.any(status >= len(STATUS)) or np.any(first > 8) or np.any(update > 8)
            or np.any((status >= 4) != (first > 0)) or np.any((status >= 3) != (update > 0))
            or np.any((first > 0) & (first < update)) or (control and np.any(status > 4))):
        raise ValueError('bad first-response record')
    quiet = status >= 2
    followed = quiet & (update > 0) & (update <= horizon)
    raw = (first > 0) & (first <= horizon)
    event = raw if control else raw & (status == 6)
    result = status.copy()
    result[quiet & ~followed] = 2
    result[followed & ~raw] = 3
    result[event] = 6
    return result


def assess(status, first, update, horizon, control, zero):
    """Arrays are view by offset by history. One offset applies through the whole horizon."""
    if status.ndim != 3 or not 0 < zero < status.shape[1]-1:
        raise ValueError('missing alignment')
    outcome = deadline(status, first, update, horizon, control)
    stats = {}
    for field, cut in [('quiet', 2), ('follow', 3), ('raw', 4), ('event', 6)]:
        hit = outcome >= cut
        for key, y in (('zero', hit[:, zero]), ('all', hit.all(1)), ('any', hit.any(1))):
            stats[field+'_'+key] = int(y.sum())
    nominal, stable, possible = hit[:, zero], hit.all(1), hit.any(1)
    lost = nominal & ~stable
    for j, k in enumerate(REASONS):
        stats['lost_'+k] = int((lost & (outcome.min(1) == j)).sum())
    sparse = hit[:, [0, zero, -1]]
    span = first.max(1)-first.min(1)
    stats.update(three_false=int((sparse.all(1) & ~stable).sum()),
                 three_missed=int((~sparse.any(1) & possible).sum()),
                 gained=int((possible & ~nominal).sum()), moved=int((stable & (span > 0)).sum()))
    for t in range(8):
        stats[f'span_{t}s'] = int((stable & (span == t)).sum())
    return stats, stable, lost


def summarize(profile, clock, status, first, update, passages, seeds):
    if (status.ndim != 4 or status.shape[1:3] != (len(CASES), len(WIDE))
            or first.shape != status.shape or update.shape != status.shape):
        raise ValueError('missing treatment')
    for j, (shape, axis, m) in enumerate(CASES):
        for band in BANDS:
            idx = [WIDE.index(o) for o in band]
            planes = [x[:, j][:, idx] for x in (status, first, update)]
            for h in HORIZONS:
                stats, stable, lost = assess(*planes, h, j == 0, band.index(0))
                for name, result in [('stable', stable), ('lost', lost)]:
                    stats[name+'_pooled_pct'] = round(float(result.mean()*100), 6)
                    a = paired(np.zeros_like(result), result, passages, seeds)
                    stats.update({name+'_'+k: v for k, v in a.items()})
                yield dict(profile=profile, clock=clock, shape=shape, axis=axis, shift_m=m,
                           start_ms=round(1000*band[0]/RATE), end_ms=round(1000*band[-1]/RATE),
                           deadline_s=h, scheduled=stable.size, **stats)
