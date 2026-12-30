"""Report-time decisions for steps and ramps on a frozen image track."""
import numpy as np

from .pixel_clock import RECEIPTS
from .report_projection import CASES

ONSET = 6.
DURATION = 6.
ARMS = (('control', 'control', 0),) + tuple(
    (shape, axis, m) for shape in ('step', 'ramp') for axis in ('along', 'right')
    for m in (-60, -25, 25, 60))
STATUS = ('no_baseline', 'already_warning', 'no_update', 'quiet_at_end',
          'control_warning', 'changed_mask', 'incremental')


def scenarios(constant, measured):
    """Simulation side only. The first four nominal receipts precede the change."""
    if (constant.shape != (len(CASES), *measured.shape, 3) or measured.ndim != 2 or measured.shape[1] != 12
            or not np.isfinite(measured).all() or (measured[:, :4] >= ONSET).any()
            or (measured[:, 4:] <= ONSET).any() or (measured > RECEIPTS).any()):
        raise ValueError('incompatible measurement timeline')
    fraction = np.clip((measured-ONSET)/DURATION, 0., 1.)
    out = np.empty((len(ARMS), *measured.shape, 3))
    amount = np.zeros(out.shape[:-1])
    out[0] = constant[0]
    for j, (shape, axis, m) in enumerate(ARMS[1:], 1):
        x = constant[CASES.index((axis, m))]
        ratio = fraction if shape == 'ramp' else (measured >= ONSET).astype(float)
        amount[j] = ratio*m
        out[j] = np.where((ratio == 1.)[..., None], x,
                          constant[0]+ratio[..., None]*(x-constant[0]))
    return out, amount


def rolling(lens, reports, anchors, code):
    """Four most recent scheduled receipts, in exposure order with no future data."""
    if (lens.model != 1 or lens.f <= 0 or reports.ndim != 4 or reports.shape[1:] != (*code.shape, 3)
            or code.shape[1] != 12 or anchors.shape != (*code.shape, 2)
            or not np.isfinite(anchors[code == 0]).all() or not np.isfinite(reports).all()):
        raise ValueError('bad residual inputs')
    uv, inside = lens.project(reports)
    valid = inside & (code[None] == 0)
    indices = np.arange(9)[:, None]+np.arange(4)
    included = valid[:, :, indices]
    residual = np.where(valid[..., None], uv-anchors, 0.)
    n = included.sum(-1)
    mean = residual[:, :, indices].sum(-2)/np.maximum(n[..., None], 1)
    scores = np.linalg.norm(mean*1000./lens.f, axis=-1)
    mask = (included*np.array([1, 2, 4, 8])).sum(-1).astype('u1')
    scores[n < 2] = np.nan
    scores[:, :, 1:][~included[:, :, 1:, 3]] = np.nan
    return scores, mask, ~inside


def decide(scores, masks, threshold):
    """Classify first outcomes. A later cleaner warning cannot replace a first alert."""
    if (scores.ndim != 3 or scores.shape[-1] != 9 or masks.shape != scores.shape
            or not np.isfinite(threshold) or threshold <= 0. or np.isinf(scores).any()
            or not np.allclose(scores[..., 0], scores[:1, :, 0], equal_nan=True)
            or not (masks[..., 0] == masks[:1, :, 0]).all()):
        raise ValueError('unmatched control or invalid scores')
    active = np.isfinite(scores)
    calls = scores >= threshold
    supported = active[..., 1:]
    post = calls[..., 1:]
    first = np.where(post.any(-1), post.argmax(-1)+1, 0)
    last = (supported*np.arange(1, 9)).max(-1)
    i = first[..., None]
    blocked = np.take_along_axis(np.maximum.accumulate(calls[:1], axis=-1), i, axis=-1)[..., 0]
    changed = np.take_along_axis(masks != masks[:1], i, axis=-1)[..., 0]
    status = np.select([~active[..., 0], calls[..., 0], last == 0, first == 0, blocked, changed],
                       [0, 1, 2, 3, 4, 5], default=6)
    return status.astype('u1'), np.where(status >= 4, first, 0).astype('u1'), last.astype('u1')


def summarize(status, first, last, magnitude, group):
    if (status.ndim != 1 or first.shape != status.shape or last.shape != status.shape
            or magnitude.shape != status.shape or group.shape != status.shape
            or not np.array_equal(first > 0, status >= 4) or (first > last).any()
            or (status >= len(STATUS)).any()):
        raise ValueError('inconsistent endpoint')
    out = {k: int((status == j).sum()) for j, k in enumerate(STATUS)}
    ok = status >= 2
    new = status == 6
    def median(values):
        return round(float(np.median(values)), 4) if len(values) else None
    out.update(scheduled=len(first), quiet=int(ok.sum()), followed=int((ok & (last > 0)).sum()),
               followed_to_end=int((ok & (last == 8)).sum()), warned=int((first > 0).sum()),
               warning_median_s=median(first[first > 0]), incremental_median_s=median(first[new]),
               incremental_median_abs_m=median(abs(magnitude[new])))
    keys = sorted(set(group))
    for j in range(1, 9):
        warned = (first > 0) & (first <= j)
        extra = warned & new
        out[f'warned_{j}s'] = int(warned.sum())
        out[f'incremental_{j}s'] = int(extra.sum())
        out[f'balanced_{j}s'] = round(float(np.mean([extra[group == k].mean() for k in keys])), 8)
    return out
