"""Reachable first responses when a report keeps its exposure in every rolling window."""
import numpy as np

from .projection_anchors import BITS
from .projection_interval import OFFSETS, WIDE
from .projection_onset_interval import CASES, HORIZONS
from .projection_terms import paired
from .report_projection import CUT


DIGITS = np.indices((3,)*4).reshape(4, -1).T
TAKE = tuple(WIDE.index(t) for t in OFFSETS)


def choices(slots):
    """-1 is a real missing choice. -2 pads the three-choice development panel."""
    if (slots.ndim != 3 or slots.shape[0] != len(OFFSETS) or slots.shape[-1] != 12
            or slots.dtype.kind != 'i' or not slots.size or np.any((slots < -1) | (slots >= 480))):
        raise ValueError('bad time associations')
    ordered = np.sort(slots, axis=0)
    first = np.ones_like(ordered, bool)
    first[1:] = ordered[1:] != ordered[:-1]
    if np.any(first.sum(0) > 3):
        raise ValueError('unexpected number of exposure choices')
    levels = np.sort(np.where(first, ordered, 480), axis=0)[:3]
    rank = (slots[None] > levels[:, None]).sum(0)
    return np.where(levels == 480, -2, levels).transpose(1, 2, 0), rank


def local(levels, rank, anchors, uv, inside, focal):
    """Score each four-report combination once and index the common-offset paths."""
    if (levels.ndim != 3 or levels.shape[1:] != (12, 3) or anchors.shape != (480, 2)
            or rank.shape != (len(OFFSETS), len(levels), 12) or inside.dtype.kind != 'b'
            or inside.shape != (len(CASES), len(levels), 12) or uv.shape != (*inside.shape, 2)
            or not np.isfinite(uv[inside]).all() or not np.isfinite(focal) or focal <= 0):
        raise ValueError('wrong projection dimensions')
    valid, codes, masks, ranks = [], [], [], []
    for j in range(9):
        x = levels[:, j+np.arange(4), DIGITS]
        ok = (x != -2).all(-1)
        if not np.isfinite(anchors[x[x >= 0]]).all():
            raise ValueError('missing selected image point')
        keep = (x[None] >= 0) & inside[:, :, None, j:j+4] & ok[None, ..., None]
        residual = np.where(keep[..., None], uv[:, :, None, j:j+4]-anchors[x], 0.)
        n = keep.sum(-1)
        norm = np.linalg.norm(residual.sum(-2)/np.maximum(1, n[..., None])*1000./focal, axis=-1)
        support = (n >= 2) & ((j == 0) | keep[..., -1])
        valid.append(ok)
        codes.append(np.where(support, 1+(norm >= CUT), 0).astype('u1'))
        masks.append((keep @ np.array([1, 2, 4, 8])).astype('u1'))
        ranks.append(rank[..., j:j+4] @ np.array([27, 9, 3, 1]))
    return tuple(map(np.stack, (valid, codes, masks, ranks)))


def paths(valid, codes, masks):
    """Return possible first times and whether a history without an event exists by each deadline.

    A live path has a quiet baseline and neither stream has warned. Once the first
    response occurs, all continuations have the same verdict. Live paths with the
    same last three choices have identical sets of future decisions.
    """
    if (codes.ndim != 4 or codes.shape[0] != 9 or codes.shape[-1] != 81 or not codes.size
            or codes.shape != masks.shape or valid.shape != (9, *codes.shape[2:])
            or valid.dtype != bool or masks.dtype != np.uint8 or codes.dtype != np.uint8
            or np.any(masks > 15) or np.any(codes > 2) or np.any(masks[~np.broadcast_to(valid[:, None], masks.shape)])
            or np.any(codes[0] != codes[0, :1]) or np.any(masks[0] != masks[0, :1])):
        raise ValueError('invalid rolling inputs')
    support = BITS[masks] >= 2
    support[1:] &= (masks[1:] & 8) != 0
    if np.any((codes > 0) != support) or not valid.any(-1).all():
        raise ValueError('score and support disagree')
    shape = codes.shape[1:3]
    live = codes[0] == 1
    failed = (valid[0] & ~live).any(-1)
    first = np.zeros((*shape, 8), bool)
    failed_by = []
    for j in range(1, 9):
        # Drop the oldest digit, retain the shared three and append the new one.
        suffix = live.reshape(*shape, 3, 27).any(-2)
        reached = (suffix[..., None] & valid[j].reshape(1, shape[1], 27, 3)).reshape(*shape, 81)
        ctrl = codes[j, :1] == 2
        hit = codes[j] == 2
        good = hit & ~ctrl & (masks[j] == masks[j, :1])
        good[0] = ctrl[0]
        first[..., j-1] = (reached & good).any(-1)
        failed |= (reached & (hit | ctrl) & ~good).any(-1)
        live = reached & ~(hit | ctrl)
        if j in HORIZONS:
            failed_by.append(failed | live.any(-1))
    return first, np.stack(failed_by, axis=-1)


def common_paths(status, first):
    """Convert the common-offset archive to the same set of outcomes."""
    if (status.shape != first.shape or status.ndim != 3 or status.shape[1] != len(OFFSETS)
            or status.shape[0] != len(CASES) or np.any((status >= 4) != (first > 0))):
        raise ValueError('bad archived first responses')
    events = status == 6
    events[0] = first[0] > 0
    times = (events[..., None] & (first[..., None] == np.arange(1, 9))).any(1)
    fail = (~events[..., None] | (first[..., None] > HORIZONS)).any(1)
    return times, fail


def summarize(profile, clock, shared, varying, groups, seeds):
    t, f = shared
    u, g = varying
    if (t.shape != u.shape or f.shape != g.shape or t.ndim != 4 or t.shape[1] != len(CASES)
            or t.shape[-1] != 8 or f.shape != (*t.shape[:-1], len(HORIZONS))
            or np.any(t & ~u) or np.any(f & ~g)):
        raise ValueError('common choices must be a subset')
    for j, (shape, axis, shift) in enumerate(CASES):
        for k, h in enumerate(HORIZONS):
            a, b = t[:, j, :, :h].sum(-1), u[:, j, :, :h].sum(-1)
            stable, every = ~f[:, j, :, k], ~g[:, j, :, k]
            if np.any(stable & (a == 0)) or np.any(every & (b == 0)):
                raise ValueError('no reachable outcome')
            values = dict(common_all=stable, varying_all=every, common_any=a > 0, varying_any=b > 0,
                          lost=stable & ~every, gained=(a == 0) & (b > 0), varying_moved=every & (b > 1),
                          common_moved=stable & (a > 1), newly_moved=every & (a == 1) & (b > 1),
                          added_time=b > a)
            out = {x: int(y.sum()) for x, y in values.items()}
            for name in ('varying_all', 'lost', 'gained'):
                y = values[name]
                stats = paired(np.zeros_like(y), y, groups, seeds)
                out[name+'_pooled_pct'] = round(float(y.mean()*100), 6)
                out.update({name+'_'+r: v for r, v in stats.items()})
            yield dict(profile=profile, clock=clock, shape=shape, axis=axis, shift_m=shift,
                       deadline_s=h, scheduled=stable.size, **out)
