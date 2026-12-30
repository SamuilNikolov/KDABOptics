"""One optical-only extension for a tied initial track selection."""
from collections import Counter

import numpy as np

from .pixel_clock import RECEIPTS
from .projection_anchors import ARMS, BITS, SHAPE
from .projection_encounter import code_blocks
from .projection_terms import paired
from .report_projection import FPS, LOCK, MIN_COUNT, Lock, evaluate, match, select


WAIT = 2*LOCK


def extend(frames):
    """Continue counting only on an original tie. Earlier selections remain final."""
    first = select(frames)
    if first.status != 'ambiguous':
        return first, first, LOCK
    counts = Counter()
    for slot, objects in frames.items():
        if slot >= WAIT:
            continue
        tracks = [r['track'] for r in objects]
        if len(set(tracks)) != len(tracks):
            raise ValueError('duplicate appearance')
        counts.update(tracks)
    (key, top), (_, second) = counts.most_common(2)
    status = 'short' if top < 2*MIN_COUNT else 'ambiguous' if top == second else 'used'
    return first, Lock(key if status == 'used' else None, status, top, second), WAIT


def observations(frames, lock, start):
    rows = {}
    if lock.track is not None:
        for slot, objects in sorted(frames.items()):
            if slot < start:
                continue
            for r in objects:
                if r['track'] == lock.track:
                    point = (*r['anchor_px'], r['width_px'])
                    if slot in rows or len(point) != 3 or not np.isfinite(point).all() or point[2] <= 0.:
                        raise ValueError('invalid observation')
                    rows[slot] = point
    return rows


def associate(lock, start, rows, age, retained):
    """Exclude early requests even when their nearest image is after the decision."""
    exposures = np.array(list(rows), dtype=int)
    if start < LOCK or np.any(exposures < start):
        raise ValueError('observation before selection')
    index, reason = match(lock, exposures, age, retained)
    early = retained & np.isfinite(age) & (RECEIPTS-age < start/FPS)
    reason[early] = 6
    valid = reason == 0
    slots = np.full(age.shape, -1, int)
    points = np.full((*age.shape, 2), np.nan)
    slots[valid] = exposures[index[valid]]
    xy = np.array(list(rows.values()), float).reshape(-1, 3)
    points[valid] = xy[index[valid], :2]
    return slots, reason, points


def score(lens, reports, lock, start, rows, age, retained):
    slots, reason, points = associate(lock, start, rows, age, retained)
    delta, mask = evaluate(lens, reports, points, reason)[:2]
    if delta.shape != (len(ARMS), SHAPE[0], 3, 2) or np.any(mask != mask[0]):
        raise ValueError('different packet membership across displacements')
    calls = np.stack([code_blocks(mask[0], v) for v in delta])
    return slots, reason, delta, mask[0], calls


def proximity(mask, slots, tag):
    """Count distinct used exposures and repeated comparisons only on usable blocks."""
    used = (mask[..., None] & [1, 2, 4, 8]) > 0
    used &= (BITS[mask] >= 2)[..., None]
    valid = used.reshape(slots.shape)
    if (tag.shape != slots.shape or not np.isin(tag, (0, 1, 2)).all()
            or np.any(valid & ((slots < 0) | (tag == 0)))):
        raise ValueError('missing proximity check')
    far = valid & (tag == 2)
    return (far.reshape(used.shape).any(-1), int(valid.sum()), int(far.sum()),
            len(np.unique(slots[valid])), len(np.unique(slots[far])))


def summarize(profile, sky, original, current, planned, flagged, groups, seeds, counts):
    """Axes are recording, displacement, history, block. Preserve gaps and all attempts."""
    if (original.ndim != 4 or original.shape[1] != len(ARMS) or original.shape[-1] != 3
            or original.shape != current.shape or original.shape != planned.shape
            or groups.shape != (len(original),) or groups.shape != seeds.shape
            or flagged.shape != original[:, 0].shape or flagged.dtype.kind != 'b'):
        raise ValueError('incompatible decisions')
    for x in (original, current, planned):
        if not np.isin(x, (0, 1, 2)).all() or np.any((x > 0) != (x[:, :1] > 0)):
            raise ValueError('inconsistent availability')
    if np.any((original > 0) & (current != original)):
        raise ValueError('changed original decision')
    old, now = original[:, 0] > 0, current[:, 0] > 0
    extra = now & ~old
    if np.any((original != current) & old.any(-1).any(-1)[:, None, None, None]):
        raise ValueError('changed a previously supported recording')
    if np.any(flagged & ~extra) or np.any(now & (planned[:, 0] == 0)):
        raise ValueError('unpaired reference or flag')
    more_full = now.all(-1) & ~old.all(-1)
    control = current[:, 0] == 2
    coverage = paired(old, now, groups, seeds)
    for j, (axis, m) in enumerate(ARMS):
        def event(x):
            return (x[:, j] == 2) & ((x[:, 0] == 1) if m else True)
        before, after, ideal = map(event, (original, current, planned))
        added = after & extra
        available = more_full & (~control.any(-1) if m else True)
        joined = available & (current[:, j] == 2).any(-1)
        flags = dict(original_usable=old, usable=now, extra=extra,
                     extra_control=control & extra, extra_warned=(current[:, j] == 2) & extra,
                     extra_quiet=(current[:, 0] == 1) & extra,
                     original_event=before, event=after, extra_event=added,
                     flagged=flagged, flagged_control=control & flagged, flagged_event=added & flagged,
                     analytical_on_extra=ideal & extra, common_event=ideal & added,
                     extra_complete=more_full, extra_partial=extra.any(-1) & ~more_full,
                     extra_complete_control=more_full & control.any(-1),
                     extra_complete_eligible=available, extra_complete_event=joined,
                     extra_first=extra[..., 0], extra_second=extra[..., 1], extra_third=extra[..., 2])
        yield dict(profile=profile, clock='shared', sky=sky, axis=axis, shift_m=m,
                   scheduled=old.size, histories=more_full.size, **counts,
                   **{name: int(x.sum()) for name, x in flags.items()},
                   extra_passages=len(np.unique(groups[extra.any(-1).any(-1)])),
                   pooled_pp=round(100.*added.mean().item(), 6),
                   coverage_pooled_pp=round(100.*extra.mean().item(), 6),
                   **paired(before, after, groups, seeds),
                   **{'coverage_'+k: v for k, v in coverage.items()})
