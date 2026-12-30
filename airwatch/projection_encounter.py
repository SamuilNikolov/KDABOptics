"""Aggregate three disjoint four-receipt blocks into one scheduled encounter replay."""
import numpy as np

from .projection_anchors import BITS
from .projection_terms import paired
from .report_projection import CASES, CUT


def code_blocks(mask, delta):
    """0 unavailable, 1 observed quiet, 2 observed warning. Last axis is chronological."""
    if (mask.ndim != 2 or mask.shape[-1] != 3 or not mask.size or mask.dtype != np.uint8
            or np.any(mask > 15) or delta.shape != (*mask.shape, 2) or np.any(np.isinf(delta))
            or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None])):
        raise ValueError('bad report masks or residuals')
    return np.where(BITS[mask] >= 2, 1+(np.linalg.norm(delta, axis=-1) >= CUT), 0).astype('u1')


def count(current, baseline):
    mask, code = current
    base_mask, base_code = baseline
    for m, c in (current, baseline):
        if (m.shape != mask.shape or c.shape != mask.shape or mask.ndim != 3
                or mask.shape[-1] != 3 or not mask.size or m.dtype != np.uint8 or m.max() > 15
                or not np.isin(c, (0, 1, 2)).all() or np.any((c > 0) != (BITS[m] >= 2))):
            raise ValueError('unpaired encounter blocks')
    available = code > 0
    calls = code == 2
    before = base_code == 2
    matched = available & (mask == base_mask)
    gained = matched & calls & ~before
    lost = matched & before & ~calls
    row = {}
    for key, x in [('usable', available), ('warned', calls), ('matched', matched),
                   ('matched_control', matched & before), ('matched_warned', matched & calls),
                   ('new', gained), ('cleared', lost)]:
        row['blocks_'+key] = int(x.sum())
    # One row in this distribution for each history, including empty histories.
    seen, warned = available.sum(-1), calls.sum(-1)
    for i in range(4):
        for j in range(i+1):
            row[f'seen{i}_warn{j}'] = int(((seen == i) & (warned == j)).sum())
    any_support = matched.any(-1)
    full = matched.all(-1)
    partial = any_support & ~full
    c = (matched & before).any(-1)
    y = (matched & calls).any(-1)
    block_new = gained.any(-1)
    quiet = full & ~c
    event = quiet & y
    flags = dict(unobserved=seen == 0, incomplete=(seen > 0) & (seen < 3), complete=seen == 3,
                 any_warning=warned > 0, complete_warning=(seen == 3) & (warned > 0),
                 incomplete_warning=(seen < 3) & (warned > 0),
                 possible_warning=(seen < 3) | (warned > 0),
                 matched_none=~any_support, matched_partial=partial, matched_full=full,
                 any_new_block=block_new, new_with_control=block_new & c,
                 new_with_unmatched_control=block_new & ~c & before.any(-1),
                 partial_new_no_control=partial & y & ~before.any(-1),
                 matched_new=y & ~c, matched_cleared=c & ~y, matched_both=y & c,
                 matched_quiet=any_support & ~y & ~c, full_quiet_control=quiet,
                 full_new=event, full_cleared=full & c & ~y, full_both=full & c & y,
                 full_quiet=quiet & ~y)
    row.update({name: int(x.sum()) for name, x in flags.items()})
    if (row['any_new_block'] != row['new_with_control']+row['matched_new']
            or row['matched_new'] != row['full_new']+row['partial_new_no_control']
            +row['new_with_unmatched_control']
            or row['full_new']+row['full_cleared']+row['full_quiet']+row['full_both'] != row['matched_full']):
        raise ValueError('incomplete transition partition')
    row['scheduled'] = seen.size
    row['full_new_pct'] = round(float(100.*event.mean()), 6)
    row['full_conditional_pct'] = round(float(100.*event[quiet].mean()), 6) if quiet.any() else None
    return row, quiet, event


def contrast(quiet, event, ref_quiet, ref_event, groups, seeds):
    """Contrast to +25 m forward. All scheduled histories remain in the paired difference."""
    if (any(x.shape != quiet.shape or x.dtype.kind != 'b' for x in (quiet, event, ref_quiet, ref_event))
            or np.any(event & ~quiet) or np.any(ref_event & ~ref_quiet)):
        raise ValueError('responses need complete quiet controls')
    common = quiet & ref_quiet
    n = int(common.sum())
    gain, loss = event & ~ref_event, ref_event & ~event
    return dict(gained=int(gain.sum()), lost=int(loss.sum()),
                scheduled_pp=round(100.*(int(event.sum())-int(ref_event.sum()))/event.size, 6),
                common=n, common_new=int(event[common].sum()), common_forward=int(ref_event[common].sum()),
                common_gain=int(gain[common].sum()), common_loss=int(loss[common].sum()),
                common_pp=round(float(100.*(event[common].mean()-ref_event[common].mean())), 6) if n else None,
                **paired(ref_event, event, groups, seeds))


def summarize(profile, name, groups, seeds, cases):
    result = {k: count(cases[k], cases['control', 0]) for k in CASES}
    _, ref_quiet, ref_event = result['along', 25]
    for (axis, m), (row, quiet, event) in result.items():
        changes = contrast(quiet, event, ref_quiet, ref_event, groups, seeds)
        yield dict(profile=profile, clock=name, axis=axis, shift_m=m, **row,
                   **{'vs_forward_'+k: v if m else None for k, v in changes.items()})
