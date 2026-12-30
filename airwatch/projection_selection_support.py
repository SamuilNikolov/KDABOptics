"""Paired report comparisons with one candidate-specific exposure schedule per recording."""
import math

import numpy as np

from .projection_selection import METRICS, outcomes


FIELDS = ('usable', *METRICS, 'common_control', 'extra', 'changed')
BATCH = 1024


def counts(calls, mask, common_calls, common_mask):
    """Match the same candidate under individual and common exposure eligibility."""
    for x, m in ((calls, mask), (common_calls, common_mask)):
        if (m.shape != x.shape[1:] or m.dtype != np.uint8 or m.max() > 15
                or np.any((x > 0) != (np.array([j.bit_count() for j in range(16)])[m] >= 2))):
            raise ValueError('bad window support')
    if (calls.shape != common_calls.shape or np.any((mask & common_mask) != common_mask)
            or np.any((mask == common_mask) & (calls != common_calls))):
        raise ValueError('common reports lost or decisions changed on identical membership')
    support, events = outcomes(calls[None])
    shared, prior = outcomes(common_calls[None])
    return np.array([support.sum(), *events[0].sum((1, 2)), prior[0, 0].sum(),
                     (support & ~shared).sum(), (shared & (mask != common_mask)).sum()], dtype=np.int64)


def batches(sizes, batch=BATCH):
    """Generate mixed-radix indices in recording order with bounded memory."""
    if (not len(sizes) or any(type(n) is not int or n < 1 for n in sizes)
            or type(batch) is not int or batch < 1 or math.prod(sizes) > np.iinfo(np.int64).max):
        raise ValueError('invalid assignment space')
    total = math.prod(sizes)
    for start in range(0, total, batch):
        code = np.arange(start, min(start+batch, total), dtype=np.int64)
        choices = np.empty((len(code), len(sizes)), dtype=np.int64)
        for j in reversed(range(len(sizes))):
            code, choices[:, j] = np.divmod(code, sizes[j])
        yield choices


def enumerate_rates(candidates, original, shared_n, stop, batch=BATCH):
    """Track joint rate extrema and a representative assignment for each, without storing the grid."""
    if (not candidates or any(x.ndim != 2 or not x.size or x.shape[1] != len(FIELDS)
                              or x.dtype.kind != 'i' or x.min() < -288 or x.max() > 288 for x in candidates)):
        raise ValueError('incompatible counts')
    sizes = [len(c) for c in candidates]
    max_n = sum(int(c[:, 0].max()) for c in candidates)
    n0, w0 = map(int, original[:2])
    if not (0 <= w0 <= n0 <= shared_n <= max_n and n0 > 0 and max_n <= 10**9):
        raise ValueError('invalid baseline')
    extrema = {}
    n = improved = same = passed = peak = 0
    peak_low = peak_high = None
    for indices in batches(sizes, batch):
        stop()
        values = np.zeros((len(indices), len(FIELDS)), dtype=np.int64)
        for x, j in zip(candidates, indices.T, strict=True):
            values += x[j]
        usable, warnings = values[:, :2].T
        shared_w, extra, changed = values[:, -3:].T
        if (np.any(usable != shared_n+extra) or np.any(extra < 0) or np.any(changed < 0)
                or np.any(warnings < 0) or np.any(warnings > usable)
                or np.any(shared_w < 0) or np.any(shared_w > shared_n)):
            raise ValueError('incompatible alternative support')
        n += len(indices)
        diff = warnings*shared_n-shared_w*usable
        improved += int((diff < 0).sum())
        same += int((diff == 0).sum())
        passed += int(((warnings*n0 <= w0*usable) & (usable > n0)).sum())
        top = values[usable == max_n]
        if len(top):
            peak += len(top)
            peak_low = top.min(0) if peak_low is None else np.minimum(peak_low, top.min(0))
            peak_high = top.max(0) if peak_high is None else np.maximum(peak_high, top.max(0))
        for label, func in (('low', np.argmin), ('high', np.argmax)):
            # Use cross products to resolve the exact extremum, including equal fractions.
            k = 0
            while True:
                score = warnings*usable[k]-warnings[k]*usable
                nxt = func(score)
                if score[nxt] == 0:
                    break
                k = nxt
            ties = int(np.sum(score == 0))
            a, b = int(warnings[k]), int(usable[k])
            if label in extrema:
                u, v, count, choice = extrema[label]
                sign = (a*v-b*u)*(1 if label == 'low' else -1)
                if sign >= 0:
                    extrema[label] = u, v, count+(ties if sign == 0 else 0), choice
                    continue
            extrema[label] = a, b, ties, indices[k].copy()
    if not peak or n != math.prod(sizes):
        raise ValueError('incomplete enumeration')
    info = dict(choices=n, max_coverage_choices=peak, gains_within_rate=passed,
                lower=improved, unchanged=same, higher=n-improved-same)
    for side, (w, m, mult, _) in extrema.items():
        info.update({side+'_warnings': w, side+'_usable': m, side+'_multiplicity': mult,
                     side+'_pct': 100.*w/m})
    return info, peak_low, peak_high, {k: v[3] for k, v in extrema.items()}


def summarize(groups, arrays, motion, shared_n, stop):
    """Resolve count bounds per recording, then aggregate within passages and across passages."""
    if (len(arrays) != len(groups) or len(motion) != len(arrays) or len(set(groups)) < 2
            or any(not 0 <= j < len(a) for j, a in zip(motion, arrays, strict=True))):
        raise ValueError('invalid recordings or reference choices')
    start = np.sum([a[0] for a in arrays if len(a) == 1], axis=0)
    ref = np.sum([a[j] for a, j in zip(arrays, motion, strict=True)], axis=0)
    info, peak_low, peak_high, choices = enumerate_rates(arrays, start, shared_n, stop)
    group = np.asarray(groups)
    ids, sizes = np.unique(group, return_counts=True)
    windows = 96*3*sizes
    output = []
    for k, metric in enumerate(FIELDS):
        row = dict(metric=metric, scheduled=int(windows.sum()), common_usable=int(shared_n),
                   original=int(start[k]), motion=int(ref[k]), peak_low=int(peak_low[k]),
                   peak_high=int(peak_high[k]))
        for side, fn in (('low', np.argmin), ('high', np.argmax)):
            pick = np.array([fn(a[:, k]) for a in arrays])
            choices[metric+'_'+side] = pick
            counts_by_view = np.array([x[j, k] for x, j in zip(arrays, pick, strict=True)])
            per = np.array([counts_by_view[group == i].sum() for i in ids])
            rate = 100.*per/windows
            pooled = 100.*(per.sum()-per)/(windows.sum()-windows)
            equal = (rate.sum()-rate)/(len(rate)-1)
            part = dict(total=int(per.sum()), pooled=100.*per.sum()/windows.sum(), equal=rate.mean(),
                        omit_p_min=pooled.min(), omit_p_max=pooled.max(), omit_e_min=equal.min(),
                        omit_e_max=equal.max(), positive=int((per > 0).sum()))
            row.update({side+'_'+key: value for key, value in part.items()})
        row.update({key: value if metric == 'control' else None for key, value in info.items()})
        output.append(row)
    return output, choices
