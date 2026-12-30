"""Attainable counts for a fixed choice among initially tied optical tracks."""
import math

import numpy as np


ARMS = (('control', 0), ('along', -25), ('along', 25), ('right', -25), ('right', 25))
METRICS = ('control', 'behind', 'forward', 'left', 'right',
           'right_minus_forward', 'left_minus_behind', 'forward_minus_behind')
POLICIES = ('recording', 'window')
SIDES = ('low', 'high')


def outcomes(calls):
    """One quiet control is shared by all displaced arms. Retain the support separately."""
    if (calls.ndim != 4 or calls.shape[1] != len(ARMS) or not calls.size
            or not np.isin(calls, (0, 1, 2)).all()
            or np.any((calls != 0) != (calls[:1, :1] != 0))):
        raise ValueError('incompatible candidate decisions')
    support = calls[0, 0] > 0
    events = (calls == 2).astype('i1')
    events[:, 1:] *= calls[:, :1] == 1
    _, behind, ahead, left, right = np.moveaxis(events, 1, 0)
    contrasts = np.stack((right-ahead, left-behind, ahead-behind), axis=1)
    return support, np.concatenate((events, contrasts), axis=1)


def extrema(values):
    """Minimize each endpoint and its negative separately. Never mix candidates within a contrast."""
    if (values.ndim != 4 or not values.size or values.dtype.kind != 'i'
            or np.any((values < -1) | (values > 1))):
        raise ValueError('bad paired outcomes')
    counts = values.sum(axis=(2, 3))
    row = np.arange(values.shape[1])
    indices = np.stack((counts.argmin(0), counts.argmax(0)))
    fixed = counts[indices, row]
    changes = np.stack((values.argmin(0), values.argmax(0)))
    flexible = np.take_along_axis(values, changes, axis=0).sum(axis=(2, 3))
    return np.stack((fixed, flexible)), indices, changes


def summarize(groups, sizes, support, chosen, bounds):
    """All scheduled windows are retained. The control rate additionally uses available decisions."""
    n = len(groups)
    shape = n, len(METRICS)
    flights = np.unique(groups)
    if (len(flights) < 2 or sizes.shape != (n,) or sizes.dtype.kind not in 'iu' or sizes.min() < 1
            or support.shape != (n, 96, 3) or support.dtype.kind != 'b' or not support.any()
            or chosen.shape != shape or bounds.shape != (n, 2, 2, len(METRICS))
            or np.any(bounds[:, 1, 0] > bounds[:, 0, 0]) or np.any(bounds[:, 1, 1] < bounds[:, 0, 1])
            or np.any(bounds[:, 0, 0] > chosen) or np.any(bounds[:, 0, 1] < chosen)
            or np.any(bounds[sizes == 1] != chosen[sizes == 1, None, None])):
        raise ValueError('inconsistent bounds or evidence')
    original = sizes == 1
    totals = dict(scheduled=support.size, original_usable=int(support[original].sum()),
                  usable=int(support.sum()), views=n, ties=int((~original).sum()),
                  choices=math.prod(sizes.tolist()), passages=len(flights))
    denominators = np.array([support[groups == g].size for g in flights])
    for j, name in enumerate(METRICS):
        start = int(chosen[original, j].sum())
        for i, policy in enumerate(POLICIES):
            stats = dict(metric=name, policy=policy, original=start, motion=int(chosen[:, j].sum()), **totals)
            for k, side in enumerate(SIDES):
                counts = bounds[:, i, k, j]
                per = np.array([counts[groups == g].sum() for g in flights])
                rate = 100.*per/denominators
                total = int(counts.sum())
                pooled = 100.*(total-per)/(support.size-denominators)
                equal = (rate.sum()-rate)/(len(flights)-1)
                fields = dict(added=total-start, total=total, pooled=100.*total/support.size,
                              equal=float(rate.mean()), omit_p_min=float(pooled.min()),
                              omit_p_max=float(pooled.max()), omit_e_min=float(equal.min()),
                              omit_e_max=float(equal.max()), positive=int((per > 0).sum()),
                              usable_pct=100.*total/totals['usable'] if name == 'control' else None)
                stats.update({side+'_'+key: value for key, value in fields.items()})
            yield stats
