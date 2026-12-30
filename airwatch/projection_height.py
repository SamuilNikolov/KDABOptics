"""Paired height-only responses and horizontal responses at a common height offset."""
import numpy as np

from .projection_axes import ARMS, BITS, CUT, MISSING, RULES, paired


HEIGHTS = (0, -10, 10, -25, 25)
NAMES = ('fixed', *RULES)
TIMING = ('shared', 'late100')


def raise_reports(xyz):
    """Stack up offsets in the outer dimension. Keep horizontal components and histories intact."""
    if xyz.ndim != 4 or xyz.shape[0] != len(ARMS) or xyz.shape[-2:] != (12, 3) or not np.isfinite(xyz).all():
        raise ValueError('bad reports')
    out = np.broadcast_to(xyz, (len(HEIGHTS), *xyz.shape)).copy()
    out[..., 2] += np.array(HEIGHTS)[:, None, None, None]
    return out.reshape(-1, *xyz.shape[1:])


def decide(delta, mask, cuts):
    """Inputs for one recording, with axes height, arm, window, then coordinate."""
    if (mask.ndim != 3 or mask.shape[:2] != (len(HEIGHTS), len(ARMS)) or not mask.size
            or mask.dtype != np.uint8 or np.any(mask > 15) or delta.shape != (*mask.shape, 2)
            or np.any(np.isinf(delta)) or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None])
            or cuts.shape != (3,) or not np.isfinite(cuts).all() or np.any(cuts < 0.)):
        raise ValueError('invalid comparison inputs')
    norm = np.linalg.norm(delta, axis=-1)
    scores = np.stack((norm, norm, abs(delta[..., 0]), abs(delta[..., 1])))
    call = scores >= np.r_[CUT, cuts][:, None, None, None]
    return np.where(BITS[mask] >= 2, call, MISSING).astype('u1')


def compare(mask, calls, h, k, j):
    """For a height-only shift use zero height as baseline. Otherwise keep height fixed."""
    b = h if k else 0
    before, after = mask[b, 0], mask[h, k]
    base = calls[j, b, 0] == 1
    raw = calls[j, h, k] == 1
    ok, was = BITS[after] >= 2, BITS[before] >= 2
    both = ok & was & (before == after)
    quiet = both & ~base
    return dict(raw=raw, base=base, mask=after, ok=ok, was=was, both=both,
                quiet=quiet, new=raw & quiet, clear=both & base & ~raw)


def summarize(profile, name, records, groups, seeds):
    masks = np.stack([r[0] for r in records], axis=2)
    calls = np.stack([r[1] for r in records], axis=3)
    if (masks.ndim != 4 or masks.shape[:3] != (len(HEIGHTS), len(ARMS), len(groups))
            or calls.shape != (len(NAMES), *masks.shape) or masks.dtype != np.uint8
            or np.any(masks > 15) or np.any(~np.isin(calls, (0, 1, MISSING)))
            or np.any((calls != MISSING) != (BITS[masks] >= 2))):
        raise ValueError('incompatible decisions')
    for h, z in enumerate(HEIGHTS):
        for k, (axis, m) in enumerate(ARMS):
            for j, rule in enumerate(NAMES):
                a = compare(masks, calls, h, k, j)
                # Compare the height response across rules, the horizontal response across heights.
                ref = compare(masks, calls, 0, k, j) if k else compare(masks, calls, h, k, 1)
                new, old = a['new'], ref['new']
                same = a['mask'] == ref['mask']
                common = a['quiet'] & ref['quiet'] & same
                lost, added = old & ~new, new & ~old
                valid = a['ok']
                previous = a['was']
                n = int(common.sum())
                row = dict(profile=profile, clock=name, up_m=z, axis=axis, shift_m=m, rule=rule,
                           scheduled=valid.size, baseline=int(previous.sum()), usable=int(valid.sum()),
                           support_lost=int((previous & ~valid).sum()), support_gained=int((valid & ~previous).sum()),
                           changed=int((valid & previous & ~a['both']).sum()), matched=int(a['both'].sum()),
                           baseline_raw=int(a['base'].sum()), raw=int(a['raw'].sum()),
                           matched_base=int((a['both'] & a['base']).sum()),
                           matched_raw=int((a['both'] & a['raw']).sum()), quiet=int(a['quiet'].sum()),
                           new=int(new.sum()), cleared=int(a['clear'].sum()),
                           contrast='zero_height' if k else 'calibrated_norm',
                           reference_new=int(old.sum()), gained=int(added.sum()), lost=int(lost.sum()),
                           lost_support=int((lost & ~a['both']).sum()),
                           lost_prior_warning=int((lost & a['both'] & a['base']).sum()),
                           lost_different_mask=int((lost & a['quiet'] & ~same).sum()),
                           lost_quiet=int((lost & common).sum()), common_quiet=n,
                           common_new=int((new & common).sum()), common_ref=int((old & common).sum()),
                           common_pp=round(100.*(int((new & common).sum())-int((old & common).sum()))/n, 6)
                           if n else None, difference_pp=round(100.*(int(new.sum())-int(old.sum()))/valid.size, 6),
                           **paired(old, new, groups, seeds))
                if (row['lost'] != sum(row['lost_'+x] for x in
                                      ('support', 'prior_warning', 'different_mask', 'quiet'))
                        or row['matched_raw']-row['matched_base'] != row['new']-row['cleared']):
                    raise ValueError('unbalanced transitions')
                yield row
