"""Monte Carlo variation from target reports, conditional on the optics and donor clocks."""
import numpy as np

from .pixel_clock import DRAWS, SEED, Signals, noise


REPEATS = 64
ARMS = (('control', 0), ('along', 25), ('right', 25))
NAMES = ('shared', 'late100')
MEASURES = ('window_support', 'window_event', 'full_support', 'full_event', 'quiet_start',
            'first_4s', 'first_8s')


def schedules(passage):
    if type(passage) is not int or not 1 <= passage <= 9:
        raise ValueError('unknown passage')
    indices = [passage]+[100000+10*j+passage for j in range(1, REPEATS+1)]
    draws = [noise(i) for i in indices]
    return [SEED+i for i in indices], Signals(*(np.concatenate([getattr(d, key) for d in draws])
                                                for key in ('jitter', 'retained', 'reading_error', 'noise')))


def counts(codes, masks, status, first):
    """Preserve each full-panel replicate. Control events are raw, shifts require a quiet control."""
    if (codes.shape != (3, (REPEATS+1)*DRAWS, 3) or codes.shape != masks.shape
            or first.shape != codes.shape[:2] or first.shape != status.shape
            or np.any((status >= 4) != (first > 0)) or np.any(status > 6)
            or np.any(first > 8) or np.any(codes > 2) or np.any(masks > 15)):
        raise ValueError('bad paired outcomes')
    support = (codes[:1] > 0) & (masks == masks[:1])
    quiet = support & (codes[:1] == 1)
    quiet[0] = support[0]
    event = quiet & (codes == 2)
    full = support.all(-1)
    complete = quiet.all(-1) & event.any(-1)
    incremental = status == 6
    incremental[0] = first[0] > 0
    values = (support.sum(-1), event.sum(-1), full, complete, status >= 2,
              incremental & (first <= 4), incremental)
    return np.stack(values).reshape(len(MEASURES), 3, REPEATS+1, DRAWS).sum(-1)


def spread(panel):
    if panel.shape != (REPEATS+1,) or not np.isfinite(panel).all():
        raise ValueError('need one original and the full set of repeats')
    sample = panel[1:]
    sd = sample.std(ddof=1)
    stats = dict(original=panel[0], average=sample.mean(), sd=sd, low=sample.min(), high=sample.max(),
                 mcse=sd/np.sqrt(REPEATS))
    return {k: round(float(x), 8) for k, x in stats.items()}


def summarize(data, groups):
    """Dimensions are age, recording, endpoint, direction, replicate."""
    if (data.shape != (2, 55, len(MEASURES), 3, REPEATS+1) or groups.shape != (55,)
            or data.dtype.kind != 'i' or np.any(data < 0) or len(np.unique(groups)) != 9):
        raise ValueError('incomplete panel')
    for j, field in enumerate(MEASURES):
        scheduled = DRAWS*(3 if field.startswith('window') else 1)
        values = data[:, :, j]
        if np.any(values > scheduled):
            raise ValueError('too many outcomes')
        include = (0,) if field == 'quiet_start' else range(4)
        for k in include:
            axis = ARMS[k][0] if k < 3 else 'right_minus_along'
            both = values[:, :, k] if k < 3 else values[:, :, 2]-values[:, :, 1]
            for i, clock in enumerate((*NAMES, 'late_minus_shared')):
                x = both[i] if i < 2 else both[1]-both[0]
                by_passage = np.stack([x[groups == g].mean(0) for g in np.unique(groups)])
                for scale, panel in [('count', x.sum(0)), ('pooled_pp', 100.*x.mean(0)/scheduled),
                                     ('equal_pp', 100.*by_passage.mean(0)/scheduled)]:
                    yield dict(endpoint=field, axis=axis, clock=clock, scale=scale,
                               repeats=REPEATS, scheduled=55*scheduled, **spread(panel))
