"""Paired first-warning rules with adjacent or disjoint four-receipt windows."""
import numpy as np

from .projection_change import ARMS, paired
from .projection_onset import STATUS
from .report_projection import CUT


LAGS = (0, 1, 4)
BITS = np.array([i.bit_count() for i in range(16)])


def decisions(scores, masks, lag):
    """Use only the first raw response after a quiet baseline, even if it earns no credit."""
    if (lag not in LAGS or scores.ndim != 3 or not scores.size or scores.shape[-1] != 9
            or masks.shape != scores.shape or masks.dtype != np.uint8 or np.any(masks > 15)
            or np.any(np.isinf(scores)) or np.any(scores < 0)
            or np.any(masks[..., 0] != masks[:1, :, 0])
            or not np.allclose(scores[..., 0], scores[:1, :, 0], equal_nan=True, atol=1e-10, rtol=0.)):
        raise ValueError('bad schedule or unmatched opening comparison')
    support = BITS[masks] >= 2
    support[..., 1:] &= (masks[..., 1:] & 8) != 0
    if not np.array_equal(support, np.isfinite(scores)):
        raise ValueError('scores inconsistent with report membership')
    # Both constituents are strictly post-baseline. Lag zero recovers the single check.
    prior, now = slice(1, 9-lag), slice(1+lag, 9)
    active = support[..., prior] & support[..., now]
    raises = (scores[..., prior] >= CUT) & (scores[..., now] >= CUT)
    matched = masks == masks[:1]
    same = matched[..., prior] & matched[..., now]
    quiet = support[..., 0] & (scores[..., 0] < CUT)
    end = np.arange(1+lag, 9)
    first = np.where(quiet & raises.any(-1), raises.argmax(-1)+1+lag, 0)
    last = np.max(active*end, axis=-1)
    # Membership is checked at the two constituents of the treatment's first response.
    index = np.maximum(0, first-lag-1)[..., None]
    agree = np.take_along_axis(same, index, axis=-1)[..., 0]
    blocked = (first[:1] > 0) & (first[:1] <= first)
    status = np.select([~support[..., 0], ~quiet, last == 0, first == 0, blocked, ~agree],
                       [0, 1, 2, 3, 4, 5], default=6)
    overlap = BITS[(masks[..., prior] >> lag) & masks[..., now]]
    count = np.take_along_axis(overlap, index, axis=-1)[..., 0]
    shared = np.where((first > 0) & (lag > 0), count, -1)
    # Bit 0 denotes an opportunity at 1 s. Retain all opportunities, even after an alert.
    opportunities = np.sum(active*(1 << (end-1)), axis=-1)
    return dict(status=status.astype('u1'), first=first.astype('u1'), last=last.astype('u1'),
                opportunities=opportunities.astype('u1'), shared=shared.astype('i1'))


def summarize(ref, candidate, lag, shifted, horizon, passage, aircraft):
    """Amounts are counted over all scheduled histories unless a denominator is given."""
    state = np.stack([ref['status'], candidate['status']])
    time = np.stack([ref['first'], candidate['first']])
    pair = paired(state, time, shifted, horizon, passage, aircraft)
    original, confirmed = pair.pop('fixed'), pair.pop('change')
    stage = state[1]
    quiet = stage >= 2
    available = quiet & ((candidate['opportunities'].astype(int) & ((1 << horizon)-1)) != 0)
    raw = (time[1] > 0) & (time[1] <= horizon)
    # Delay is defined only for the paired endpoint, never for a missing alert.
    both = ((time > 0) & (time <= horizon)).all(axis=0)
    if shifted:
        both &= (state == STATUS.index('incremental')).all(axis=0)
    delay = time[1, both].astype(int)-time[0, both]
    if (lag not in LAGS or len(delay) != pair['both'] or np.any(delay < lag)
            or np.any(raw & ~available) or np.any(raw & (time[0] == 0))
            or np.any((stage == 2) != (quiet & (candidate['opportunities'] == 0)))):
        raise ValueError('inconsistent confirmation timeline')
    median = float(np.median(delay)) if len(delay) else None
    loss = quiet & ~available
    row = dict(lag_s=lag, single=original, response=confirmed, **pair,
               opportunities=int(available.sum()), unavailable=int(loss.sum()), raw=int(raw.sum()),
               prior_control=int((raw & (stage == 4)).sum()) if shifted else 0,
               changed_mask=int((raw & (stage == 5)).sum()), median_delay_s=median,
               scheduled_pct=round(100.*confirmed/len(stage), 6),
               quiet_pct=round(100.*confirmed/pair['quiet'], 6) if pair['quiet'] else None)
    if row['raw'] != confirmed+row['prior_control']+row['changed_mask']:
        raise ValueError('first warnings do not partition')
    for s in range(1, 9):
        early = raw & (time[1] <= s)
        if s <= horizon:
            row[f'by_{s}s'] = int((early & (stage == 6)).sum() if shifted else early.sum())
        else:
            row[f'by_{s}s'] = None
    for s in range(8):
        row[f'delay_{s}s'] = int((delay == s).sum())
    for k in range(4):
        row[f'shared_{k}'] = int((raw & (candidate['shared'] == k)).sum()) if lag else None
    return row
