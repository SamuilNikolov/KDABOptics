"""Paired change in warning yield when the simulated report is 100 ms older."""
import numpy as np

from .projection_retiming import ARMS, BITS, CUT, OFFSETS, ZERO

MISSING = -2


def compare(masks, deltas, starts, common):
    """Axes are age, arm and joint exposure selection. Positive means a gain."""
    if (masks.shape[:2] != (2, len(ARMS)) or masks.ndim != 3 or masks.dtype.kind not in 'ui'
            or masks.min() < 0 or masks.max() > 15 or deltas.shape != (*masks.shape, 2)
            or common.shape != (len(OFFSETS), len(starts)) or starts[0] != 0
            or np.any(np.diff(starts) <= 0) or starts[-1] >= masks.shape[2]):
        raise ValueError('incompatible paired histories')
    stops = np.r_[starts[1:], masks.shape[2]]
    if np.any((common < starts) | (common >= stops)):
        raise ValueError('common selection belongs to a different window')
    valid = BITS[masks] >= 2
    if np.isinf(deltas).any() or not (np.isfinite(deltas) == valid[..., None]).all():
        raise ValueError('inconsistent score availability')
    supported = valid.all(axis=0)
    supported &= supported[:1]
    equal = (masks == masks[0, :1]).all(axis=0)
    equal &= equal[:1]
    # Require support and identical report membership within each selection.
    # A different joint choice can retain a different set of observations.
    full = np.logical_and.reduceat(supported, starts, axis=1)
    included = full & np.logical_and.reduceat(equal, starts, axis=1)
    warn = np.linalg.norm(deltas, axis=-1) >= CUT
    event = warn & ~warn[:, :1]
    event[:, 0] = warn[:, 0]
    change = event[1].astype(int)-event[0]
    gains = np.add.reduceat(change == 1, starts, axis=1, dtype=int)
    losses = np.add.reduceat(change == -1, starts, axis=1, dtype=int)
    shared = np.where(included[:, None], change[:, common], MISSING)
    return dict(choices=np.broadcast_to(stops-starts, included.shape), full=full,
                included=included, gains=np.where(included, gains, MISSING),
                losses=np.where(included, losses, MISSING), common=shared,
                base=included & event[0, :, :][:, common[ZERO]],
                older=included & event[1, :, :][:, common[ZERO]])


def rate_bounds(lower, upper, included, groups):
    """Equal passage weighting among passages with at least one eligible window."""
    by_pass = []
    for group in np.unique(groups):
        keep = (groups == group)[:, None] & included
        if keep.any():
            by_pass.append([100*value[keep].mean() for value in (lower, upper)])
    result = dict(contributing=len(by_pass))
    for k, (side, values) in enumerate((('low', lower), ('high', upper))):
        pooled = equal = low = high = None
        if by_pass:
            pooled = round(float(values[included].mean()*100), 6)
            rates = np.asarray(by_pass)[:, k]
            equal = round(float(rates.mean()), 6)
            if len(rates) > 1:
                omit = (rates.sum()-rates)/(len(rates)-1)
                low, high = (round(float(x), 6) for x in (omit.min(), omit.max()))
        for key, x in zip(('pooled', 'equal', 'omit_min', 'omit_max'), (pooled, equal, low, high)):
            result[side+'_'+key+'_pp'] = x
    return result


def summarize(profile, groups, records):
    groups = np.asarray(groups)
    if not records or groups.shape != (len(records),):
        raise ValueError('mismatched passage labels')
    for k, (axis, m) in enumerate(ARMS):
        data = {name: np.stack([r[name][k] for r in records]) for name in records[0]}
        keep = data['included']
        signed = data['common']
        n = data['choices']
        g, l = data['gains'], data['losses']
        if (np.any((signed == MISSING) != ~keep[:, None])
                or np.any(keep & ((g < 0) | (l < 0) | (g+l > n)))):
            raise ValueError('missing or inconsistent paired counts')
        zero = signed[:, ZERO]
        # If both signs are possible the same window can attain either endpoint.
        lower = (g == n).astype(int)-(l > 0)
        upper = (g > 0).astype(int)-(l == n)
        if np.any(keep[:, None] & ((signed < lower[:, None]) | (signed > upper[:, None]))):
            raise ValueError('common choices outside the paired range')
        common_counts = np.where(keep[:, None], signed, 0).sum(axis=(0, 2))
        fields = dict(no_support=~data['full'], changed_mask=data['full'] & ~keep,
                      eligible=keep, original=data['base'], older=data['older'],
                      gained=zero == 1, lost=zero == -1, gain_all=g == n, loss_all=l == n,
                      gain_any=g > 0, loss_any=l > 0, both_signs=(g > 0) & (l > 0))
        row = dict(profile=profile, axis=axis, shift_m=m, endpoint='new' if m else 'warning',
                   scheduled=keep.size, passages=len(np.unique(groups)))
        row.update({name: int(x.sum()) for name, x in fields.items()})
        if (row['eligible']+row['changed_mask']+row['no_support'] != row['scheduled']
                or row['older']-row['original'] != row['gained']-row['lost']
                or common_counts[ZERO] != row['gained']-row['lost']):
            raise ValueError('unbalanced paired transitions')
        measures = (common_counts[ZERO], common_counts.min(), common_counts.max(),
                    lower[keep].sum(), upper[keep].sum())
        for key, value in zip(('net', 'common_min', 'common_max', 'varying_min', 'varying_max'), measures):
            row[key] = int(value) if keep.any() else None
        row.update(rate_bounds(lower, upper, keep, groups))
        yield row
