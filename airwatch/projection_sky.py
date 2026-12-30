"""Pair visual measurements by planned view, report history and four-receipt block."""
import numpy as np

from .projection_anchors import ARMS, BITS
from .projection_terms import paired


SKIES = ('high-noon', 'backlight', 'cold-front', 'sunset', 'three-decks')
PROFILES = ('guarded', 'bundled')
PREFIX = ('used', 'ambiguous', 'short', 'empty')


def transitions(original, current, regions):
    """Count both directions. An event requires support on its own side only."""
    gain = current & ~original
    loss = original & ~current
    values = dict(gained=gain, lost=loss)
    for name, region in regions.items():
        values[name+'_gain'] = gain & region
        values[name+'_loss'] = loss & region
    return values


def changes(original, current, groups, seeds):
    """Keep the scheduled denominator even if the comparison is unavailable."""
    diff = current.astype(int)-original.astype(int)
    totals = diff.sum(axis=(1, 2))
    n = diff.size-diff[0].size
    omitted = (totals.sum()-totals)*100./n
    return dict(pooled_pp=round(float(100.*diff.mean()), 6),
                largest_config=int(abs(totals).max()),
                omit_config_low_pp=round(float(omitted.min()), 6),
                omit_config_high_pp=round(float(omitted.max()), 6),
                **paired(original, current, groups, seeds))


def compare(mask, codes, slots, status, groups, seeds):
    """The first condition is the reference. Return one row per condition and shift.

    Mask axes are condition, camera configuration, history, block. Codes add
    an arm axis after condition. All five arms must have identical membership.
    Slots index individual receipts, including those with no optical match.
    """
    if (mask.ndim != 4 or mask.shape[0] < 2 or mask.shape[1] < 2 or mask.shape[-1] != 3
            or not mask.size or mask.dtype != np.uint8 or mask.max() > 15
            or status.shape != mask.shape[:2] or not np.isin(status, PREFIX).all()
            or groups.shape != (mask.shape[1],) or seeds.shape != groups.shape
            or slots.shape != (*mask.shape[:-1], 12) or slots.dtype.kind != 'i'
            or np.any((slots < -1) | (slots >= 480))
            or codes.shape != (len(mask), len(ARMS), *mask.shape[1:])
            or not np.isin(codes, (0, 1, 2)).all()
            or np.any((codes != 0) != (BITS[mask[:, None]] >= 2))):
        raise ValueError('incompatible condition panel')
    members = (mask[..., None] & [1, 2, 4, 8]) > 0
    times = slots.reshape(members.shape)
    locked = status == 'used'
    if np.any(members & (times < 0)) or np.any((times >= 0) & ~locked[..., None, None, None]):
        raise ValueError('packet without an optical observation')
    usable = codes[:, 0] > 0
    quiet = codes[:, 0] == 1
    common = usable & usable[0]
    identical = common & (mask == mask[0])
    same_time = identical & ((times == times[0]) | ~members).all(-1)
    both_quiet = identical & quiet & quiet[0]
    all_reports = identical.all(0)
    all_times = same_time.all(0)
    all_quiet = both_quiet.all(0)
    size = usable.sum(-1)
    for j, (axis, m) in enumerate(ARMS):
        warned = codes[:, j] == 2
        eligible = quiet if m else usable
        event = warned & eligible
        for k in range(len(status)):
            matched = identical[k]
            aligned = same_time[k]
            both = both_quiet[k] if m else matched
            seen = size[k]
            full = seen == 3
            full_event = eligible[k].all(-1) & warned[k].any(-1)
            shared = common[k]
            unique = usable[k] ^ usable[0]
            zones = dict(unique=unique, packets=shared & ~matched,
                         eligibility=matched & ~both,
                         times=both & ~aligned, aligned=both & aligned)
            flags = dict(usable=usable[k], warnings=warned[k], control=~quiet[k] & usable[k],
                         quiet=quiet[k], event=event[k], cleared=(codes[k, 0] == 2) & ~warned[k],
                         no_windows=seen == 0, partial=(seen > 0) & ~full, complete=full,
                         complete_warning=full & warned[k].any(-1),
                         complete_quiet=quiet[k].all(-1), complete_event=full_event,
                         previous=event[0], support_gain=usable[k] & ~usable[0],
                         support_loss=usable[0] & ~usable[k], shared=shared, identical=matched,
                         same_exposures=aligned, both_eligible=both, both_timed=both & aligned,
                         matched_current=event[k] & matched, matched_reference=event[0] & matched,
                         both_current=event[k] & both, both_reference=event[0] & both,
                         timed_current=event[k] & both & aligned, timed_reference=event[0] & both & aligned,
                         **transitions(event[0], event[k], zones),
                         all_usable=usable.all(0), all_reports=all_reports, all_times=all_times,
                         all_quiet=all_quiet, all_quiet_times=all_quiet & all_times,
                         all_event=event[k] & all_reports,
                         all_quiet_response=warned[k] & all_quiet,
                         all_timed_response=warned[k] & all_times & (all_quiet if m else all_reports))
            def group_count(keep):
                return len(np.unique(groups[keep.any(axis=(1, 2))]))
            counts = {key: int(x.sum()) for key, x in flags.items()}
            for side, field in [('gain', 'gained'), ('loss', 'lost')]:
                if sum(counts[region+'_'+side] for region in zones) != counts[field]:
                    raise ValueError('transition partition incomplete')
            support = changes(usable[0], usable[k], groups, seeds)
            yield k, dict(axis=axis, shift_m=m, scheduled=shared.size, histories=seen.size,
                          configs=len(groups),
                          **{'prefix_'+x: int((status[k] == x).sum()) for x in PREFIX},
                          **counts, all_report_passages=group_count(all_reports),
                          all_quiet_passages=group_count(all_quiet), both_passages=group_count(both),
                          **changes(event[0], event[k], groups, seeds),
                          **{'coverage_'+key: value for key, value in support.items()})
