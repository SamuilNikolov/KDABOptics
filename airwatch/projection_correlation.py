"""Couple three temporal error models on the same simulated 1 Hz positions."""
import numpy as np

from .pixel_clock import DRAWS, NOISE, RECEIPTS, SEED
from .projection_anchors import BITS
from .projection_terms import paired
from .report_projection import CASES, CUT


ORIGINAL = .9**5
LEVELS = (ORIGINAL, 0., .9)
ARMS = tuple(k for k in CASES if abs(k[1]) in (0, 25))


def recur(draws, rho):
    """Use a stationary initial draw and retain the same variance for all later times."""
    if (draws.ndim != 3 or not draws.size or draws.shape[-1] != 3 or draws.dtype.kind != 'f'
            or not np.isfinite(draws).all() or not -1 < rho < 1):
        raise ValueError('bad innovation sequence')
    y = draws.copy()
    scale = np.sqrt(1.-rho**2)
    for i in range(1, y.shape[1]):
        y[:, i] = rho*y[:, i-1]+scale*draws[:, i]
    return y


def histories(passage, noise):
    """Recover the innovations and compare them with the original random stream."""
    shape = (DRAWS, len(RECEIPTS))
    if noise.shape != (*shape, 4) or not np.isfinite(noise).all():
        raise ValueError('invalid original report errors')
    x = noise[..., :3]
    draws = x.copy()
    draws[:, 1:] = (x[:, 1:]-ORIGINAL*x[:, :-1])/np.sqrt(1.-ORIGINAL**2)
    rng = np.random.default_rng(SEED+passage)
    # Jitter, receipt retention, age availability and age error precede position errors.
    for _ in range(4):
        rng.random(shape)
    raw = rng.normal(size=(*shape, 4))*NOISE
    np.testing.assert_allclose(draws, raw[..., :3], atol=1e-13, rtol=0.)
    np.testing.assert_array_equal(raw[..., 3], noise[..., 3])
    np.testing.assert_allclose(recur(draws, ORIGINAL), x, atol=1e-13, rtol=0.)
    # Preserve the archived values exactly for the unchanged control.
    return draws, np.stack((x, recur(draws, 0.), recur(draws, .9)))


def compare(mask, warn, displaced, groups, seeds):
    """First axis indexes error models. Second indexes control and altered coordinates."""
    if (mask.ndim != 5 or mask.shape[:2] != (len(LEVELS), 2) or mask.shape[-1] != 3
            or not mask.size or mask.dtype != np.uint8 or mask.max() > 15 or warn.dtype.kind != 'b'
            or mask.shape != warn.shape or groups.shape != (mask.shape[2],) or seeds.shape != groups.shape
            or np.any(warn & (BITS[mask] < 2))):
        raise ValueError('bad paired window evidence')
    if not displaced and (np.any(mask[:, 0] != mask[:, 1]) or np.any(warn[:, 0] != warn[:, 1])):
        raise ValueError('nonidentical control copies')
    base, altered = mask[:, 0], mask[:, 1]
    prior, calls = warn[:, 0], warn[:, 1]
    usable = BITS[altered] >= 2
    matched = usable & (base == altered)
    new = matched & ~prior & calls
    event = new if displaced else calls
    common = matched & matched[0] & (base == base[0])
    all_quiet = (common & ~prior).all(0)
    full = usable.all(-1)
    rows = []
    for k, rho in enumerate(LEVELS):
        # Both coordinate copies at each correlation must use exactly the same packets.
        keep = common[k]
        yes, original = event[k], event[0]
        gained, lost = keep & yes & ~original, keep & original & ~yes
        seen = usable[k].sum(-1)
        flags = dict(usable=usable[k], warnings=calls[k], matched=matched[k],
                     matched_control=matched[k] & prior[k], new=new[k],
                     cleared=matched[k] & prior[k] & ~calls[k], event=yes,
                     no_windows=seen == 0, partial=(seen > 0) & (seen < 3),
                     complete=full[k], complete_warned=full[k] & calls[k].any(-1),
                     common=keep, common_original=keep & original, common_current=keep & yes,
                     common_both=keep & yes & original, gained=gained, lost=lost,
                     different_mask=matched[k] & matched[0] & ~keep,
                     lost_support=matched[0] & ~matched[k], gained_support=matched[k] & ~matched[0],
                     both_quiet=keep & ~prior[0] & ~prior[k],
                     all_quiet=all_quiet, all_quiet_response=all_quiet & calls[k])
        quiet = flags['both_quiet']
        flags.update(quiet_original=quiet & calls[0], quiet_current=quiet & calls[k],
                     quiet_gained=quiet & gained, quiet_lost=quiet & lost)
        same = keep.all(-1)
        history = calls[k].any(-1)
        old = calls[0].any(-1)
        flags.update(same_complete=same, history_gained=same & history & ~old,
                     history_lost=same & old & ~history)
        changes = paired(lost, gained, groups, seeds)
        row = dict(rho=round(rho, 5), scheduled=keep.size, histories=seen.size,
                   **{key: int(value.sum()) for key, value in flags.items()},
                   pooled_pp=round(100.*(int(gained.sum())-int(lost.sum()))/keep.size, 6), **changes)
        rows.append(row)
    return rows


def summarize(profile, name, masks, residuals, groups, seeds):
    if (masks.shape[:2] != (len(LEVELS), len(ARMS)) or residuals.shape != (*masks.shape, 2)
            or masks.dtype != np.uint8 or np.any(masks > 15) or np.any(np.isinf(residuals))
            or not np.all(np.isfinite(residuals) == (BITS[masks] >= 2)[..., None])):
        raise ValueError('bad original residuals')
    warned = np.linalg.norm(residuals, axis=-1) >= CUT
    rows = []
    for i, (axis, m) in enumerate(ARMS):
        cell = compare(masks[:, [0, i]], warned[:, [0, i]], bool(m), groups, seeds)
        rows.extend(dict(profile=profile, clock=name, axis=axis, shift_m=m, **row) for row in cell)
    return rows
