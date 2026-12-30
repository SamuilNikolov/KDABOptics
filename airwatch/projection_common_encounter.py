"""Compare single-window and encounter risks on the same simulated histories."""
import numpy as np

from .projection_common_transfer import PAIRS, RULES, SHAPE
from .projection_repeats import ARMS, DRAWS, NAMES, REPEATS, spread


FIELDS = ('supported', 'warned', 'eligible', 'event')


def outcomes(code, mask):
    """Retain incomplete controls. A shifted event needs three matches and no control warning."""
    if (code.shape != (len(RULES), *SHAPE) or mask.shape != SHAPE or mask.dtype != np.uint8
            or mask.max() > 15 or not np.isin(code, (0, 1, 2)).all()
            or np.any((code > 0) != ((mask & (mask-1)) != 0))):
        raise ValueError('bad window support')
    n = (code > 0).sum(-1)
    w = (code == 2).sum(-1)
    paired = (mask == mask[:1]).all(-1)
    eligible = (n == 3) & paired & (w[:, :1] == 0)
    eligible[:, 0] = n[:, 0] == 3
    return np.stack((n, w, eligible, eligible & (w > 0)), axis=-1).astype('u1')


def total(x):
    """Recording by replicate by history, with 96 histories in a replicate."""
    return x.sum((0, 2), dtype=np.int64)


def pct(count, support):
    return np.divide(100.*count, support, out=np.full(count.shape, np.nan), where=support > 0)


def passage(num, den, groups):
    a = np.stack([pct(total(num[groups == g]), total(den[groups == g])) for g in np.unique(groups)])
    n = np.isfinite(a).sum(0)
    return n, np.divide(np.nansum(a, 0), n, out=np.full(n.shape, np.nan), where=n > 0)


def metrics(data, groups):
    """Each rate is formed within one replicate before any averaging."""
    if (data.shape != (len(groups), *SHAPE[:-1], len(FIELDS)) or data.dtype != np.uint8
            or not len(groups) or np.any(data[..., 1] > data[..., 0]) or np.any(data[..., 0] > 3)
            or np.any(data[..., 2] > (data[..., 0] == 3))
            or np.any(data[..., 3] != ((data[..., 2] == 1) & (data[..., 1] > 0)))):
        raise ValueError('invalid encounter outcomes')
    scheduled = len(groups)*DRAWS
    n, w, full, event = np.moveaxis(data[:, 0], -1, 0)
    if np.any(full != (n == 3)):
        raise ValueError('unmatched control support')
    dist = {f'seen{i}_warn{j}': total((n == i) & (w == j)) for i in range(4) for j in range(i+1)}
    complete = total(full)
    first, blocks = total(event), total(w*full)
    extra = dist['seen3_warn2']+2*dist['seen3_warn3']
    if np.any(blocks-first != extra) or np.any(complete == 0):
        raise ValueError('incomplete or inconsistent panel')
    passed = 20*blocks <= 3*complete
    encounter = 20*first <= complete
    count, mean = passage(event, full, groups)
    _, rate = passage(w*full, 3*full, groups)
    per_window = pct(blocks, 3*complete)
    any_warning = pct(first, complete)
    control = dict(**dist, unobserved=total(n == 0), incomplete=total((n > 0) & (n < 3)),
                   complete=complete, coverage_pct=100.*complete/scheduled,
                   incomplete_warning=total((n < 3) & (w > 0)), complete_warning=first,
                   blocks_usable=total(n), blocks_warned=total(w), complete_blocks_warned=blocks, extra=extra,
                   all_window_pct=pct(total(w), total(n)), complete_window_pct=per_window,
                   encounter_pct=any_warning, difference_pp=any_warning-per_window,
                   contributing=count, mean_window_pct=rate, mean_encounter_pct=mean,
                   all_window_ok=(20*total(w) <= total(n)), complete_window_ok=passed, encounter_ok=encounter,
                   lost_at_encounter=passed & ~encounter, gained_at_encounter=~passed & encounter)
    results = {'control': control}
    for j, (axis, _) in enumerate(ARMS[1:], 1):
        a, _, eligible, gained = np.moveaxis(data[:, j], -1, 0)
        if np.any(eligible & ((full == 0) | (w > 0))):
            raise ValueError('invalid shifted selection')
        count, conditional = passage(gained, eligible, groups)
        matched = total(eligible)
        new = total(gained)
        both = (n == 3) & (a == 3)
        results[axis] = dict(complete=total(a == 3), missing=total(~both), warned_control=total(both & (w > 0)),
                             changed_membership=total(both & (w == 0) & (eligible == 0)), eligible=matched,
                             event=new, conditional_pct=pct(new, matched), yield_pct=100.*new/scheduled,
                             contributing=count, mean_conditional_pct=conditional)
    return results


def paired(a, b, same):
    """Additional comparison on common eligible encounters. The order is a minus b."""
    use = (a[..., 2] == 1) & (b[..., 2] == 1) & same
    x, y = a[..., 3] == 1, b[..., 3] == 1
    n = total(use)
    plus, minus = total(use & x & ~y), total(use & ~x & y)
    return dict(common=n, added=plus, removed=minus, common_pp=pct(plus-minus, n))


def row(clock, rule, axis, field, x):
    if not np.isfinite(x).all():
        raise ValueError('undefined panel rate, report separately')
    return dict(clock=clock, rule=rule, axis=axis, measure=field, scheduled=55*DRAWS, repeats=REPEATS,
                panels_true=int(x[1:].sum()) if x.dtype == bool else None, **spread(x.astype(float)))


def summarize(records, masks, groups):
    if (records.shape != (2, 55, len(RULES), *SHAPE[:-1], len(FIELDS))
            or masks.shape != (2, 55, *SHAPE) or groups.shape != (55,) or len(np.unique(groups)) != 9):
        raise ValueError('incomplete repeated panel')
    for idx, age in enumerate(records):
        for j, rule in enumerate(RULES):
            for axis, items in metrics(age[:, j], groups).items():
                for key, x in items.items():
                    yield row(NAMES[idx], rule, axis, key, x)
        for k, (axis, _) in enumerate(ARMS):
            for a, b in PAIRS:
                label = RULES[a]+'_minus_'+RULES[b]
                for key, x in paired(age[:, a, k], age[:, b, k], True).items():
                    yield row(NAMES[idx], label, axis, key, x)
            if idx:
                same = (masks[idx, :, k] == masks[0, :, k]).all(-1)
                for j, rule in enumerate(RULES):
                    for key, x in paired(age[:, j, k], records[0, :, j, k], same).items():
                        yield row('late_minus_shared', rule, axis, key, x)
