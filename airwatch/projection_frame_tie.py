"""Earlier versus later on exact nearest-exposure ties in the simulated 30 Hz recordings."""
import numpy as np

from .projection_interval import ARMS, BITS, FPS, LOCK, MAX_GAP, RATE


MODES = ('earlier', 'later', 'plus_tick')


def choices(slots, query, receipts, kept):
    """Return original frame numbers, or -1. Only the last mode moves the request."""
    if (RATE != 240 or FPS != 30 or MAX_GAP != .05 or LOCK != 60
            or slots.ndim != 1 or slots.dtype.kind != 'i' or np.any(slots < LOCK)
            or np.any(np.diff(slots) <= 0) or query.shape != receipts.shape
            or query.shape != kept.shape or kept.dtype.kind != 'b' or not kept.size
            or query.dtype.kind != 'i' or receipts.dtype.kind != 'i'):
        raise ValueError('bad timing grid')
    selected = np.full((len(MODES), *query.shape), -1, int)
    if not slots.size:
        return selected
    at = slots.astype(np.int64)*8
    for z, delta in enumerate((0, 0, 1)):
        target = query+delta
        j = at.searchsorted(target)
        a, b = np.maximum(0, j-1), np.minimum(len(at)-1, j)
        earlier = abs(at[a]-target)
        later = abs(at[b]-target)
        choose_b = (later <= earlier if z == 1 else later < earlier) & (at[b] <= receipts)
        pos = np.where(choose_b, b, a)
        ok = (kept & (target >= LOCK*8) & (target <= receipts)
              & (abs(at[pos]-target) <= 12) & (at[pos] <= receipts))
        selected[z][ok] = slots[pos[ok]]
    return selected


def membership(chosen):
    """Encode the changed frame numbers in the same bit order as the report masks."""
    if (chosen.ndim != 4 or chosen.shape[1] != 3 or chosen.shape[-1] != 12
            or chosen.dtype.kind != 'i' or (chosen < -1).any()):
        raise ValueError('bad frame array')
    early, late, tick = np.moveaxis(chosen, 1, 0)
    if (np.any(late < early) or np.any((late >= 0) != (early >= 0))
            or np.any((tick >= 0) & (tick != late))):
        raise ValueError('assignments outside tie or boundary changes')
    change = late != early
    return (change.reshape(*change.shape[:2], 3, 4)*[1, 2, 4, 8]).sum(-1)


def paired_effect(values, groups):
    """Later minus earlier on the same scheduled windows, with equal passage weights."""
    if (values.ndim != 2 or values.shape[0] != len(groups) or len(np.unique(groups)) < 2):
        raise ValueError('missing passages')
    means = np.array([values[groups == g].mean()*100 for g in np.unique(groups)])
    drop = (means.sum()-means)/(len(means)-1)
    return dict(pooled_pp=100*values.mean(), equal_pp=means.mean(),
                omit_low_pp=drop.min(), omit_high_pp=drop.max(),
                higher=int((means > 0).sum()), lower=int((means < 0).sum()),
                tied=int((means == 0).sum()))


def summarize(clock, selected, mask, code, groups):
    changes = membership(selected)
    if (code.shape != (len(groups), len(MODES), len(ARMS), 96, 3) or mask.shape != code.shape
            or mask.dtype != np.uint8 or mask.max() > 15 or code.dtype != np.uint8 or code.max() > 2
            or changes.shape != (len(groups), 96, 3) or np.any(mask[:, 0] != mask[:, 1])
            or np.any((code > 0) != (BITS[mask] >= 2))):
        raise ValueError('inconsistent windows')
    early, late, tick = np.moveaxis(selected, 1, 0)
    shifts = late-early
    same = (mask == mask[:, :, :1]) & (code > 0)
    allowed = same & (code[:, :, :1] == 1)
    allowed[:, :, 0] = same[:, :, 0]
    event = allowed & (code == 2)
    a, b = ARMS.index(('along', 25)), ARMS.index(('along', -25))
    shared = allowed[:, :2, [a, b]].all((1, 2))
    diff = shared[:, None]*(event[:, :2, a].astype(int)-event[:, :2, b].astype(int))
    base, alt = diff.sum((0, 2, 3))
    effect = paired_effect((diff[:, 1]-diff[:, 0]).reshape(len(groups), -1), groups)
    direction = dict(signed_eligible=int(shared.sum()), early_forward_minus_behind=int(base),
                     late_forward_minus_behind=int(alt), **effect)
    for j, (axis, m) in enumerate(ARMS):
        x, y, z = np.moveaxis(event[:, :, j], 1, 0)
        first, second = code[:, 0, j], code[:, 1, j]
        common = allowed[:, :2, j].all(1)
        affected = ((changes & mask[:, 0, j]) != 0) & (first > 0)
        if np.any((first != second) & ~affected):
            raise ValueError('changed decision without a changed observation')
        yield dict(clock=clock, axis=axis, shift_m=m, scheduled_slots=early.size,
                   matched_slots=int((early >= 0).sum()), ties=int((shifts > 0).sum()),
                   gap_one=int((shifts == 1).sum()), gap_two=int((shifts == 2).sum()),
                   gap_three=int((shifts == 3).sum()), tick_lost=int(((tick < 0) & (late >= 0)).sum()),
                   windows=x.size, usable=int((first > 0).sum()), affected=int(affected.sum()),
                   early_warn=int((first == 2).sum()), late_warn=int((second == 2).sum()),
                   added=int(((first == 1) & (second == 2)).sum()),
                   removed=int(((first == 2) & (second == 1)).sum()),
                   early_event=int(x.sum()), late_event=int(y.sum()),
                   added_event=int((y & ~x).sum()), removed_event=int((x & ~y).sum()),
                   common=int(common.sum()), common_early=int((common & x).sum()),
                   common_late=int((common & y).sum()), tick_event=int(z.sum()),
                   tick_diff=int((z != y).sum()), **(direction if j == 0 else dict.fromkeys(direction)))
