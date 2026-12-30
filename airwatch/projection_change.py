"""Paired first warnings with and without subtraction of the opening residual."""
import numpy as np

from .projection_onset import ARMS as ALL, STATUS, decide
from .report_projection import CUT


ARMS = tuple(arm for arm in ALL if abs(arm[-1]) in (0, 25))
RULES = ('fixed', 'change')


def means(lens, reports, anchors, code):
    """Signed means in scaled image coordinates on four consecutive receipts."""
    if (code.ndim != 2 or code.shape[1] != 12 or reports.ndim != 4
            or reports.shape[1:] != (*code.shape, 3) or not reports.size
            or anchors.shape != (*code.shape, 2) or not np.isfinite(anchors[code == 0]).all()
            or not np.isfinite(reports).all() or lens.model != 1 or not np.isfinite(lens.f) or lens.f <= 0):
        raise ValueError('bad projected histories')
    uv, inside = lens.project(reports)
    valid = inside & (code == 0)
    residual = np.where(valid[..., None], uv-anchors, 0.)
    included = np.lib.stride_tricks.sliding_window_view(valid, 4, axis=-1)
    blocks = np.lib.stride_tricks.sliding_window_view(residual, 4, axis=2)
    mask = np.packbits(included, axis=-1, bitorder='little')[..., 0]
    n = included.sum(axis=-1)
    supported = n >= 2
    supported[..., 1:] &= included[..., 1:, -1]
    delta = (blocks.sum(axis=-1)/np.maximum(n[..., None], 1))*1000./lens.f
    return np.where(supported[..., None], delta, np.nan), mask, ~inside


def compare(delta, mask):
    """Both policies preserve the original baseline. Only follow-up scores change."""
    if (delta.shape != (*mask.shape, 2) or mask.ndim != 3 or mask.shape[-1] != 9
            or not mask.size or mask.dtype != np.uint8 or np.any(mask > 15) or np.any(np.isinf(delta))):
        raise ValueError('invalid shapes or values')
    usable = np.array([i.bit_count() >= 2 for i in range(16)])[mask]
    usable[..., 1:] &= (mask[..., 1:] & 8) != 0
    if (np.any(usable[..., None] != np.isfinite(delta))
            or not np.allclose(delta[:, :, 0], delta[:1, :, 0], equal_nan=True, atol=1e-10, rtol=0.)):
        raise ValueError('opening vectors or inclusion masks disagree')
    original = np.linalg.norm(delta, axis=-1)
    changed = np.linalg.norm(delta-delta[:, :, :1], axis=-1)
    changed[..., 0] = original[..., 0]
    scores = np.stack([original, changed])
    outcomes = [decide(x, mask, CUT) for x in scores]
    status, first, last = (np.stack(group) for group in zip(*outcomes))
    if (np.any((status[0] >= 2) != (status[1] >= 2))
            or np.any((status[0] >= 2) & (last[0] != last[1]))):
        raise ValueError('different quiet starts or follow-up')
    return dict(scores=scores, status=status, first=first, last=last)


def paired(status, first, shifted, horizon, passage, aircraft):
    """One history per column, with the original and change scores on separate rows."""
    if (status.ndim != 2 or status.shape[0] != 2 or first.shape != status.shape
            or passage.shape != status.shape[1:] or aircraft.shape != passage.shape
            or not status.size or first.dtype.kind not in 'iu' or status.dtype.kind not in 'iu'
            or np.any(status < 0) or np.any(status >= len(STATUS)) or np.any(first < 0)
            or np.any(first > 8) or horizon not in (4, 8)
            or np.any((first > 0) != (status >= 4))
            or np.any((status[0] >= 2) != (status[1] >= 2))):
        raise ValueError('incompatible paired outcomes')
    quiet = status[0] >= 2
    event = (first > 0) & (first <= horizon)
    if shifted:
        event &= status == STATUS.index('incremental')
    a, b = event
    delta = b.astype(int)-a.astype(int)
    out = dict(horizon_s=horizon, event='incremental' if shifted else 'raw',
               scheduled=len(quiet), quiet=int(quiet.sum()), fixed=int(a.sum()), change=int(b.sum()),
               lost=int((a & ~b).sum()), gained=int((b & ~a).sum()), both=int((a & b).sum()),
               difference_pp=round(100.*float(delta.mean()), 6),
               quiet_difference_pp=round(100.*float(delta[quiet].mean()), 6) if quiet.any() else None)
    labels = np.unique(passage)
    diffs, seeds = [], []
    for g in labels:
        ids = np.unique(aircraft[passage == g])
        if len(ids) != 1:
            raise ValueError('passage spans aircraft seeds')
        seeds.append(ids[0])
        diffs.append(100.*delta[passage == g].mean())
    rates = np.asarray(diffs)
    out.update(passages=len(rates), equal_pp=round(float(rates.mean()), 6),
               more=int((rates > 0).sum()), tied=int((rates == 0).sum()), fewer=int((rates < 0).sum()))
    for key, index in [('passage', labels), ('seed', np.array(seeds))]:
        if len(np.unique(index)) < 2:
            raise ValueError('cannot omit groups')
        estimate = [rates[index != j].mean() for j in np.unique(index)]
        out['omit_'+key+'_low_pp'] = round(float(min(estimate)), 6)
        out['omit_'+key+'_high_pp'] = round(float(max(estimate)), 6)
    return out
