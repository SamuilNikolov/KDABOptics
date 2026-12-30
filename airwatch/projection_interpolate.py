"""Subframe alignment on fixed optical tracks. No position reports enter the time selection."""
import numpy as np

from .projection_frame_tie import ARMS, choices, paired_effect
from .projection_interval import BITS


MODES = ('earlier', 'later', 'strict', 'fallback')
KINDS = ('dropped', 'no_track', 'gap', 'fallback', 'exact', 'midpoint', 'other')


def endpoints(slots, query, receipts, kept, locked):
    """Integer times in ticks of 1/240 s. Return frame numbers and the later endpoint weight."""
    if type(locked) is not bool or (not locked and len(slots)):
        raise ValueError('incompatible track')
    early, late = choices(slots, query, receipts, kept)[:2]
    frame = np.stack((early, late, np.full_like(early, -1), early))
    ends = np.repeat(frame[..., None], 2, axis=-1)
    weight = np.where(frame >= 0, 0., np.nan)
    kind = np.where(kept, KINDS.index('gap' if locked else 'no_track'), KINDS.index('dropped'))
    ok = early >= 0
    kind[ok] = KINDS.index('fallback')
    if slots.size:
        ticks = slots.astype(np.int64)*8
        lo = np.maximum(0, ticks.searchsorted(query, side='right')-1)
        hi = np.minimum(len(ticks)-1, ticks.searchsorted(query))
        a, b = ticks[lo], ticks[hi]
        exact = ok & (a == query) & (b == query)
        bracket = ok & (a < query) & (query < b) & (query-a <= 12) & (b-query <= 12) & (b <= receipts)
        use = exact | bracket
        kind[exact] = KINDS.index('exact')
        kind[bracket] = KINDS.index('other')
        kind[bracket & (2*query == a+b)] = KINDS.index('midpoint')
        fraction = np.divide(query-a, b-a, out=np.zeros_like(query, float), where=bracket)
        for k in (2, 3):
            ends[k, ..., 0][use] = slots[lo[use]]
            ends[k, ..., 1][use] = slots[hi[use]]
            weight[k][use] = fraction[use]
    if np.any((kind == KINDS.index('midpoint')) != (early != late)):
        raise ValueError('inconsistent tie')
    return ends, weight, kind.astype('u1')


def positions(points, ends, weight):
    """Coordinates of an observation or the linear interpolation between two observations."""
    if (points.ndim != 2 or points.shape[1] != 2 or ends.shape != (*weight.shape, 2)
            or ends.dtype.kind != 'i' or np.any(ends < -1) or np.any(ends >= len(points))
            or np.any((ends >= 0) != np.isfinite(weight)[..., None]) or np.isinf(weight).any()):
        raise ValueError('invalid optical inputs')
    valid = np.isfinite(weight)
    lo, hi = ends[valid].T
    w = weight[valid, None]
    if (np.any(lo > hi) or np.any((w < 0) | (w >= 1))
            or np.any((lo == hi) != (w[:, 0] == 0)) or not np.isfinite(points[ends[valid]]).all()):
        raise ValueError('invalid endpoint or weight')
    result = np.full((*weight.shape, 2), np.nan)
    result[valid] = points[lo]+w*(points[hi]-points[lo])
    return result


def summarize(clock, kind, mask, code, groups):
    """Pooled counts and effects with the same four-report windows retained for pairing."""
    if (mask.shape != (len(groups), len(MODES), len(ARMS), 96, 3) or code.shape != mask.shape
            or kind.shape != (len(groups), 96, 12) or kind.dtype != np.uint8 or kind.max() >= len(KINDS)
            or mask.dtype != np.uint8 or mask.max() > 15 or code.dtype != np.uint8 or code.max() > 2
            or np.any((code > 0) != (BITS[mask] >= 2)) or np.any(mask[:, (1, 3)] != mask[:, :1])
            or np.any(mask[:, 2] & ~mask[:, 0])):
        raise ValueError('inconsistent windows')
    counts = dict(zip(KINDS, map(int, np.bincount(kind.ravel(), minlength=len(KINDS))), strict=True))
    common = (code[:, :, 0] == 1).all(1) & (mask == mask[:, :1, :1]).all((1, 2))
    hit = code == 2
    valid = (code > 0) & (mask == mask[:, :, :1])
    event = valid & hit & (code[:, :, :1] == 1)
    event[:, :, 0] = hit[:, :, 0]
    f, b = ARMS.index(('along', 25)), ARMS.index(('along', -25))
    signed = (hit[:, :, f].astype(int)-hit[:, :, b])*common[:, None]
    for k, mode in enumerate(MODES):
        effect = paired_effect((signed[:, k]-signed[:, 0]).reshape(len(groups), -1), groups)
        for j, (axis, m) in enumerate(ARMS):
            a, z = event[:, 0, j], event[:, k, j]
            match = valid[:, 0, j] & valid[:, k, j] & (mask[:, k, j] == mask[:, 0, j])
            quiet = match & (code[:, 0, 0] == 1) & (code[:, k, 0] == 1)
            totals = dict(contrast=int(signed[:, k].sum()), **effect)
            yield dict(clock=clock, mode=mode, axis=axis, shift_m=m, slots=kind.size, **counts,
                       scheduled=common.size, usable=int((code[:, k, j] > 0).sum()),
                       warned=int(hit[:, k, j].sum()), events=int(z.sum()),
                       matched=int(match.sum()), matched_original=int((match & a).sum()),
                       matched_events=int((match & z).sum()), added=int((match & z & ~a).sum()),
                       removed=int((match & a & ~z).sum()), paired_quiet=int(quiet.sum()),
                       paired_original=int((quiet & a).sum()), paired_events=int((quiet & z).sum()),
                       paired_added=int((quiet & z & ~a).sum()), paired_removed=int((quiet & a & ~z).sum()),
                       common_quiet=int(common.sum()), common_events=int((common & z).sum()),
                       **(totals if j == 0 else dict.fromkeys(totals)))
