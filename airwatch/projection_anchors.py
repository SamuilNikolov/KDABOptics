"""Matched post-scoring substitution of reference image points on fixed exposures."""
import numpy as np

from .pixel_clock import DRAWS, GRID
from .report_projection import CASES, CUT, FPS

ARMS = tuple(case for case in CASES if abs(case[1]) in (0, 25))
SHAPE = (DRAWS, 12)
BITS = np.array([i.bit_count() for i in range(16)])


def images(lens, slots, code, observations, trajectory):
    """Match the original exposures before consulting the intended trajectory."""
    if (slots.shape != SHAPE or code.shape != SHAPE or trajectory.shape != (len(GRID), 3)
            or not np.array_equal(slots >= 0, code == 0) or not np.isfinite(trajectory).all()):
        raise ValueError('inconsistent exposures or reference grid')
    ok = code == 0
    seconds = slots[ok]/FPS
    if np.any((seconds < GRID[0]) | (seconds > GRID[-1])):
        raise ValueError('reference extrapolation')
    measured = np.full((*SHAPE, 2), np.nan)
    reference = np.full_like(measured, np.nan)
    seen = np.zeros(SHAPE, 'u1')
    if ok.any():
        rows = np.array([observations[int(s)] for s in slots[ok]])
        if rows.shape != (ok.sum(), 3) or not np.isfinite(rows).all() or (rows[:, 2] <= 0.).any():
            raise ValueError('invalid anchor or width')
        xyz = np.stack([np.interp(seconds, GRID, v) for v in trajectory.T], axis=-1)
        uv, inside = lens.project(xyz)
        if not inside.all() or not np.isfinite(uv).all():
            raise ValueError('reference target outside sensor')
        measured[ok] = rows[:, :2]
        reference[ok] = uv
        near = np.linalg.norm(rows[:, :2]-uv, axis=-1) < np.maximum(8., rows[:, 2]*.5)
        seen[ok] = np.where(near, 1, 2)
    return measured, reference, seen


def replace(delta, masks, offset, audit, focal):
    """Add mean measured-minus-reference error on exactly the original packet sets."""
    if (masks.shape != (DRAWS, 3) or masks.dtype != np.uint8 or masks.max() > 15
            or delta.shape != (*masks.shape, 2) or offset.shape != (*SHAPE, 2)
            or audit.shape != SHAPE or np.any(~np.isin(audit, (0, 1, 2)))
            or not np.isfinite(focal) or focal <= 0):
        raise ValueError('bad substitution fields')
    used = (masks[..., None] & [1, 2, 4, 8]) != 0
    count = BITS[masks]
    usable = count >= 2
    if (np.isinf(delta).any() or not np.array_equal(np.isnan(delta).any(-1), ~usable)
            or not np.array_equal(np.isnan(delta).all(-1), ~usable)
            or not np.isfinite(offset[used.reshape(SHAPE)]).all()
            or np.any(used & (audit.reshape(used.shape) == 0))):
        raise ValueError('missing or inconsistent evidence')
    observed = np.where(used[..., None], offset.reshape(*used.shape, 2), 0.)
    adjustment = observed.sum(axis=2)*(1000./focal)/np.maximum(count[..., None], 1)
    concern = usable & (used & (audit.reshape(used.shape) == 2)).any(axis=2)
    return delta+adjustment, concern


def paired_events(delta, ideal, masks, concern):
    """Each input has axes arm, recording, history, window and optionally coordinate."""
    if (masks.ndim != 4 or masks.shape[0] != len(ARMS) or concern.shape != masks.shape
            or delta.shape != ideal.shape or delta.shape != (*masks.shape, 2)
            or masks.dtype.kind not in 'ui' or masks.max() > 15 or masks.min() < 0):
        raise ValueError('unmatched panel')
    valid = BITS[masks] >= 2
    for data in (delta, ideal):
        if np.isinf(data).any() or not (np.isfinite(data) == valid[..., None]).all():
            raise ValueError('inconsistent response support')
    warn = np.linalg.norm(delta, axis=-1) >= CUT
    ref = np.linalg.norm(ideal, axis=-1) >= CUT
    common = valid & valid[0] & (masks == masks[0])
    new = common & warn & ~warn[0]
    new_ref = common & ref & ~ref[0]
    return dict(usable=valid, concern=valid & concern, measured=warn, reference=ref,
                measured_only=warn & ~ref, reference_only=ref & ~warn, both=warn & ref,
                neither=valid & ~warn & ~ref, matched=common, measured_new=new,
                reference_new=new_ref, new_both=new & new_ref, new_measured_only=new & ~new_ref,
                new_reference_only=new_ref & ~new)


def differences(a, b, groups):
    """Reference minus measured percentage points per scheduled window, by passage."""
    if a.shape != b.shape or len(a) != len(groups) or len(np.unique(groups)) < 2:
        raise ValueError('need matched histories and multiple passages')
    changes = b.astype(int)-a.astype(int)
    by_pass = np.array([changes[groups == g].mean() for g in np.unique(groups)])*100.
    omitted = (by_pass.sum()-by_pass)/(len(by_pass)-1)
    return dict(pooled_pp=round(float(changes.mean()*100.), 6),
                equal_pp=round(float(by_pass.mean()), 6),
                omit_low_pp=round(float(omitted.min()), 6), omit_high_pp=round(float(omitted.max()), 6),
                higher=int((by_pass > 0).sum()), lower=int((by_pass < 0).sum()))


def summarize(profile, clock, groups, records):
    delta, ideal, masks, concern = (np.stack(a, axis=1) for a in zip(*records, strict=True))
    events = paired_events(delta, ideal, masks, concern)
    groups = np.asarray(groups)
    for k, (axis, m) in enumerate(ARMS):
        indicators = {name: x[k] for name, x in events.items()}
        valid = indicators['usable']
        far = indicators['concern']
        for subset, keep in [('all', np.ones_like(valid)), ('near', valid & ~far), ('flagged', far)]:
            row = dict(profile=profile, clock=clock, axis=axis, shift_m=m, subset=subset,
                       windows=int(keep.sum()), passages=len(np.unique(groups[keep.any((1, 2))])))
            row.update({name: int((values & keep).sum()) for name, values in indicators.items()})
            if (row['both']+row['neither']+row['measured_only']+row['reference_only'] != row['usable']
                    or row['new_both']+row['new_measured_only'] != row['measured_new']
                    or row['new_both']+row['new_reference_only'] != row['reference_new']):
                raise ValueError('unbalanced counts')
            for suffix in ('', '_new'):
                effects = differences(indicators['measured'+suffix], indicators['reference'+suffix], groups)
                row.update({name+suffix: x if subset == 'all' else None for name, x in effects.items()})
            yield row
