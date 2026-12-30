"""Account for acquisition, contributing receipts, exposure times and measured image points."""
import numpy as np

from .pixel_clock import GRID
from .projection_anchors import ARMS, BITS, SHAPE
from .projection_sky import changes
from .report_projection import CUT, FPS, LOCK, Lock, evaluate, match


STAGES = ('planned', 'selected', 'membership', 'exposure', 'measured')


def schedule(lens, trajectory, age, retained):
    """Analytical reference at the closest planned exposure after the initial interval."""
    if trajectory.shape != (len(GRID), 3) or not np.isfinite(trajectory).all() or age.shape != SHAPE:
        raise ValueError('bad trajectory or age panel')
    times = np.arange(LOCK, 480)
    j, reason = match(Lock(0, 'used', LOCK, 0), times, age, retained)
    available = reason == 0
    slots = np.where(available, times[j], -1)
    t = slots[available]/FPS
    if np.any((t < GRID[0]) | (t > GRID[-1])):
        raise ValueError('planned exposure outside trajectory')
    xyz = np.stack([np.interp(t, GRID, v) for v in trajectory.T], axis=-1)
    xy, inside = lens.project(xyz)
    if not inside.all():
        raise ValueError('ideal target outside the original panel')
    origin = np.full((*SHAPE, 2), np.nan)
    origin[available] = xy
    return slots, reason, origin


def replay(lens, reports, plan, selected, reason, reference, measured):
    """The planned reference is common to every rendering of this geometry."""
    slots, planned, origin = plan
    if (planned.shape != SHAPE or reason.shape != SHAPE or reports.shape != (len(ARMS), *SHAPE, 3)
            or np.any((reason == 0) & (slots < 0)) or (not selected and np.any(reason == 0))):
        raise ValueError('incompatible original packets')
    base = evaluate(lens, reports, origin, planned)[:2]
    gate = base if selected else (np.full_like(base[0], np.nan), np.zeros_like(base[1]))
    stages = [base, gate]
    for x in (origin, reference, measured):
        stages.append(evaluate(lens, reports, x, reason)[:2])
    vectors, masks = (np.stack(t) for t in zip(*stages, strict=True))
    if (np.any(masks != masks[:, :1]) or np.any(masks[2] & ~masks[1])
            or np.any(masks[2:] != masks[2]) or np.any(np.isinf(vectors))
            or np.any(np.isfinite(vectors) != (BITS[masks] >= 2)[..., None])):
        raise ValueError('non-nested packet sets or invalid scores')
    codes = np.where(BITS[masks] >= 2, 1+(np.linalg.norm(vectors, axis=-1) >= CUT), 0)
    return masks[:, 0], vectors, codes.astype('u1')


def retention(base, current):
    if base.any():
        return round(float(100.*(base & current).sum()/base.sum()), 6)


def summarize(profile, sky, mask, codes, groups, seeds):
    """Axes are stage, optional offset arm, view, history and block."""
    if (mask.ndim != 4 or mask.shape[0] != len(STAGES) or mask.shape[-1] != 3
            or not mask.size or mask.dtype != np.uint8 or mask.max() > 15
            or groups.shape != (mask.shape[1],) or seeds.shape != groups.shape
            or codes.shape != (len(mask), len(ARMS), *mask.shape[1:])
            or not np.isin(codes, (0, 1, 2)).all()
            or np.any((codes != 0) != (BITS[mask[:, None]] >= 2))
            or np.any(mask[2:] != mask[2]) or np.any(mask[2] & ~mask[1])
            or np.any(mask[1] & ~mask[0])):
        raise ValueError('invalid stage panel')
    usable = codes[:, 0] > 0
    control = codes[:, 0] == 2
    for j, (axis, m) in enumerate(ARMS):
        raw = codes[:, j] == 2
        event = raw & ~control if m else raw
        if np.any(event[1] & ~event[0]):
            raise ValueError('initial selection added warnings')
        for k, stage in enumerate(STAGES):
            i = max(k-1, 0)
            gain = event[k] & ~event[i]
            loss = event[i] & ~event[k]
            common = usable[k] & (mask[k] == mask[i])
            flags = dict(usable=usable[k], control=control[k], raw=raw[k], event=event[k],
                         previous=event[i], gained=gain, lost=loss,
                         lost_support=usable[i] & ~usable[k], lost_event=loss & ~usable[k],
                         changed_packets=usable[k] & ~common,
                         packet_gain=gain & ~common, packet_loss=loss & usable[k] & ~common,
                         same_gain=gain & common, same_loss=loss & common,
                         planned=event[0], retained=event[0] & event[k], added=~event[0] & event[k])
            yield dict(profile=profile, clock='shared', sky=sky, axis=axis, shift_m=m,
                       stage=stage, scheduled=usable[k].size,
                       **{name: int(x.sum()) for name, x in flags.items()},
                       coverage_retained_pct=retention(usable[0], usable[k]),
                       event_retained_pct=retention(event[0], event[k]),
                       **changes(event[i], event[k], groups, seeds),
                       **{'coverage_'+key: value for key, value in changes(
                           usable[i], usable[k], groups, seeds).items()})
