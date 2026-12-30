"""Paired image-plane responses over all distinct per-report exposure choices."""
import numpy as np

from .projection_retiming import ARMS, BITS, OFFSETS, ZERO, CUT


def products(slots):
    """Expand one recording at a time. Include -1 as an ordinary missing choice."""
    if (slots.ndim != 3 or slots.shape[0] != len(OFFSETS) or slots.shape[2] != 4
            or not slots.shape[1] or slots.dtype.kind != 'i'
            or np.any((slots < -1) | (slots >= 480))):
        raise ValueError('invalid exposure array')
    ordered = np.sort(slots, axis=0)
    first = np.ones_like(ordered, bool)
    first[1:] = ordered[1:] != ordered[:-1]
    sizes = first.sum(0)
    if sizes.max() > 3:
        raise ValueError('unexpected number of exposure choices for this panel')
    levels = np.sort(np.where(first, ordered, 480), axis=0)[:3]
    counts = sizes.prod(axis=1)
    starts = counts.cumsum()-counts
    rows = np.repeat(np.arange(len(counts)), counts)
    index = np.arange(len(rows))-starts[rows]
    choices = np.empty((len(rows), 4), dtype=int)
    for k in reversed(range(4)):
        index, digit = np.divmod(index, sizes[rows, k])
        choices[:, k] = levels[digit, rows, k]
    # Locate all common offsets within the independently enumerated selections.
    rank = np.zeros(slots.shape[:2], dtype=int)
    for k in range(4):
        digit = (levels[:, None, :, k] < slots[None, :, :, k]).sum(0)
        rank = rank*sizes[:, k]+digit
    common = starts+rank
    if not np.array_equal(choices[common], slots):
        raise ValueError('lost a common-offset choice')
    return rows, starts, choices, common


def score(rows, choices, points, uv, inside, focal):
    """Use one selection per window in every arm. Score each combination once."""
    if (points.shape != (480, 2) or uv.shape != (*inside.shape, 2)
            or inside.shape != (len(ARMS), rows[-1]+1, 4)
            or inside.dtype.kind != 'b' or not np.isfinite(uv[inside]).all()
            or not np.isfinite(focal) or focal <= 0):
        raise ValueError('invalid calibrated data')
    anchors = points[choices]
    available = choices >= 0
    if not np.isfinite(anchors[available]).all():
        raise ValueError('selected absent anchor')
    valid = inside[:, rows] & available[None]
    mask = (valid @ np.array([1, 2, 4, 8])).astype('u1')
    n = valid.sum(axis=2)
    raw = np.where(valid[..., None], uv[:, rows]-anchors[None], 0.)
    delta = raw.sum(axis=2)/np.maximum(n[..., None], 1)*1000./focal
    delta[n < 2] = np.nan
    return mask, delta


def count_choices(mask, delta, starts, common):
    if (delta.shape != (*mask.shape, 2) or mask.ndim != 2 or mask.shape[0] != len(ARMS)
            or mask.dtype.kind not in 'ui' or mask.min() < 0 or mask.max() > 15
            or common.shape != (len(OFFSETS), len(starts)) or starts[0] != 0
            or np.any(np.diff(starts) <= 0) or starts[-1] >= mask.shape[1]):
        raise ValueError('invalid decision axes')
    usable = BITS[mask] >= 2
    if np.isinf(delta).any() or not (np.isfinite(delta) == usable[..., None]).all():
        raise ValueError('mask and residual disagree')
    paired = usable & (mask == mask[:1])
    warn = np.linalg.norm(delta, axis=-1) >= CUT
    event = paired & warn & ~warn[:1]
    event[0] = warn[0]
    by_offset = event[:, common]
    total = np.broadcast_to(np.diff(np.r_[starts, mask.shape[1]]), (len(ARMS), len(starts)))
    matched = np.add.reduceat(paired, starts, axis=1, dtype=int)
    hits = np.add.reduceat(event, starts, axis=1, dtype=int)
    return dict(choices=total, matched=matched, hits=hits,
                at_zero=by_offset[:, ZERO], common_any=by_offset.any(1),
                common_all=by_offset.all(1), common_support=paired[:, common].all(1))


def contrast(choices, matched, hits, at_zero, common_any, common_all, common_support):
    """The loss categories are mutually exclusive in the prespecified order."""
    every = hits == choices
    any_hit = hits > 0
    supported = matched == choices
    if (np.any((choices < 1) | (hits < 0) | (hits > matched) | (matched > choices))
            or np.any((every & ~common_all) | (common_any & ~any_hit)
                      | (common_all & ~at_zero) | (at_zero & ~common_any)
                      | (common_all & ~common_support) | (supported & ~common_support))):
        raise ValueError('incompatible event or support counts')
    loss = common_all & ~every
    new_control = loss & supported & any_hit[:1]
    new_control[0] = False
    return dict(at_zero=at_zero, common_all=common_all, varying_all=every,
                common_any=common_any, varying_any=any_hit,
                common_support=common_support, varying_support=supported,
                lost=loss, lost_support=loss & ~supported, new_control=new_control,
                quiet=loss & supported & ~new_control,
                possible_only_varying=any_hit & ~common_any,
                newly_sensitive=loss | (any_hit & ~common_any))


def summarize(profile, clock, passages, records):
    groups = np.asarray(passages)
    unique = np.unique(groups)
    if len(unique) < 2 or len(records) != len(groups):
        raise ValueError('need matched recordings from distinct passages')
    counts = {key: np.stack([r[key] for r in records], axis=1) for key in records[0]}
    flags = contrast(**counts)
    for k, (axis, m) in enumerate(ARMS):
        row = dict(profile=profile, clock=clock, axis=axis, shift_m=m,
                   endpoint='new' if m else 'warning', passages=len(unique),
                   scheduled=counts['choices'][k].size, combinations=int(counts['choices'][k].sum()))
        row.update({name: int(x[k].sum()) for name, x in flags.items()})
        if (row['lost'] != row['lost_support'] + row['new_control'] + row['quiet']
                or row['newly_sensitive'] != row['lost']+row['possible_only_varying']):
            raise ValueError('failed loss accounting')
        for name in ('varying_all', 'lost', 'newly_sensitive'):
            x = flags[name][k]
            rates = np.array([x[groups == g].mean() for g in unique])*100.
            omitted = (rates.sum()-rates)/(len(unique)-1)
            for label, value in (('pooled', x.mean()*100), ('equal', rates.mean()),
                                 ('omit_low', omitted.min()), ('omit_high', omitted.max())):
                row[f'{name}_{label}_pct'] = round(float(value), 6)
            row[f'{name}_passages'] = int((rates > 0).sum())
        yield row
