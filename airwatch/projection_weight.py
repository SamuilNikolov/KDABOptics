"""One fixed relative weight between the image coordinates on the original measured windows."""
import numpy as np

from .projection_axis_cutoff import fit
from .projection_height import ARMS, BITS, HEIGHTS, MISSING, TIMING, paired


LABELS = ('norm', 'horizontal', 'weighted')
WEIGHT = 3./5.
CASES = ((0, 0), (0, 1), (0, 2), (0, 3), (0, 4), (3, 0), (4, 0))


def score(x, mask):
    """The first two scores must reproduce the archived unweighted comparisons."""
    if (mask.ndim != 3 or mask.shape[0] != len(CASES) or mask.dtype != np.uint8
            or not mask.size or mask.max() > 15 or x.shape != (*mask.shape, 2)
            or np.any(np.isinf(x)) or np.any(np.isfinite(x) != (BITS[mask] >= 2)[..., None])):
        raise ValueError('inconsistent window inputs')
    horizontal = np.abs(x[..., 0])
    result = np.stack((np.linalg.norm(x, axis=-1), horizontal,
                       np.linalg.norm(x*[1., WEIGHT], axis=-1)))
    if np.any((result[2] < horizontal) | (result[2] > result[0])):
        raise ValueError('bad weighted score')
    return result


def events(values, cuts, masks):
    if (masks.ndim != 3 or masks.shape[0] != len(CASES) or masks.dtype != np.uint8
            or not masks.size or masks.max() > 15 or cuts.shape != (len(LABELS), masks.shape[1]) or not np.isfinite(cuts).all()
            or np.any(cuts < 0.) or values.shape != (len(LABELS), *masks.shape)
            or np.any(np.isinf(values)) or np.any(np.isfinite(values) != (BITS[masks] >= 2)[None])):
        raise ValueError('bad cutoff or changed eligibility')
    return np.where(BITS[masks] >= 2, values >= cuts[:, None, :, None], MISSING).astype('u1')


def summarize(profile, name, cuts, records, calls, masks, groups, seeds):
    if (masks.ndim != 3 or masks.dtype != np.uint8 or not masks.size or masks.max() > 15
            or calls.shape != (len(LABELS), *masks.shape) or masks.shape[:2] != (len(CASES), len(groups))
            or np.any(~np.isin(calls, (0, 1, MISSING))) or np.any((calls != MISSING) != (BITS[masks] >= 2))):
        raise ValueError('incomplete decisions')
    for k, (h, arm) in enumerate(CASES):
        axis, shift = ARMS[arm] if not h else ('up', HEIGHTS[h])
        valid = calls[0, k] != MISSING
        use = valid & (masks[k] == masks[0])
        base = (calls[:, 0] == 1) & use
        raw = calls[:, k] == 1
        quiet = use & ~base
        common = quiet.all(axis=0)
        n = int(common.sum())
        response = raw & quiet if k else raw
        for j, rule in enumerate(LABELS):
            train = [100.*r['warnings'][j]/r['support'] for r in records]
            held = [100.*raw[j, seeds == s].sum()/valid[seeds == s].sum()
                    for s in np.unique(seeds) if valid[seeds == s].any()]
            y = response[j]
            outcome = dict(profile=profile, clock=name, axis=axis, shift_m=shift, rule=rule,
                           cut_low=round(float(min(cuts[j])), 8), cut_high=round(float(max(cuts[j])), 8),
                           train_low_pct=round(float(min(train)), 6), train_high_pct=round(float(max(train)), 6),
                           held_folds=len(held), held_low_pct=round(float(min(held)), 6) if held else None,
                           held_high_pct=round(float(max(held)), 6) if held else None,
                           scheduled=valid.size, usable=int(valid.sum()), raw=int(raw[j].sum()),
                           raw_pct=round(float(100.*raw[j].sum()/valid.sum()), 6) if valid.any() else None,
                           matched=int(use.sum()), matched_raw=int((raw[j] & use).sum()),
                           matched_control=int(base[j].sum()), cleared=int((base[j] & ~raw[j]).sum()),
                           response=int(y.sum()), scheduled_pct=round(float(100.*y.mean()), 6),
                           common_quiet=n if k else None, common_response=int((y & common).sum()) if k else None,
                           common_pct=round(float(100.*y[common].mean()), 6) if k and n else None)
            for i, peer in enumerate(LABELS[:2]):
                ref = response[i]
                gained, lost = y & ~ref, ref & ~y
                contrast = dict(gained=int(gained.sum()), lost=int(lost.sum()),
                                common_gain=int((gained & common).sum()) if k else None,
                                common_loss=int((lost & common).sum()) if k else None,
                                diff_pp=round(100.*(int(y.sum())-int(ref.sum()))/valid.size, 6),
                                **paired(ref, y, groups, seeds))
                outcome.update({peer+'_'+field: v for field, v in contrast.items()})
            yield outcome
