"""Directional thresholds fitted on the unshifted controls of other aircraft seeds."""
import numpy as np

from .projection_axes import ARMS, BITS, RULES
from .projection_terms import paired


QUANTILES = (95, 99)


def scores(delta, mask):
    """Output axes rule, displacement, recording, window."""
    if (mask.ndim != 3 or mask.shape[0] != len(ARMS) or not mask.size or mask.dtype != np.uint8
            or np.any(mask > 15) or delta.shape != (*mask.shape, 2) or np.any(np.isinf(delta))
            or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None])):
        raise ValueError('inconsistent residuals')
    return np.stack((np.linalg.norm(delta, axis=-1), abs(delta[..., 0]), abs(delta[..., 1])))


def fit(controls, seeds, percentile):
    """Folds contain all recordings of the held seed and only other seeds aid calibration."""
    if (percentile not in QUANTILES or controls.ndim != 3 or seeds.shape != controls.shape[1:2]
            or len(np.unique(seeds)) != 5 or controls.shape[0] != len(RULES)
            or np.any(np.isinf(controls)) or np.any(controls < 0.)
            or np.any(np.isnan(controls) != np.isnan(controls[:1]))):
        raise ValueError('incompatible training panel')
    thresholds = np.full(controls.shape[:2], np.nan)
    records = []
    for held in np.unique(seeds):
        index = np.flatnonzero(seeds != held)
        x = controls[:, index]
        finite = np.isfinite(x[0])
        if not finite.any():
            raise ValueError('no eligible controls')
        data = x[:, finite]
        cuts = np.quantile(data, percentile/100., axis=1, method='higher')
        thresholds[:, seeds == held] = cuts[:, None]
        records.append(dict(seed=held, index=index, cut=cuts, support=data.shape[-1],
                            warnings=(data >= cuts[:, None]).sum(axis=1)))
    if not np.isfinite(thresholds).all():
        raise ValueError('incomplete thresholds')
    return thresholds, records


def summary(profile, clock, percentile, values, mask, cuts, records, groups, seeds):
    """Use each rule's own control and keep their quiet intersection."""
    if (cuts.shape != (len(RULES), len(seeds)) or values.shape != (len(RULES), *mask.shape)
            or groups.shape != seeds.shape or not np.isfinite(cuts).all() or len(records) != 5
            or mask.ndim != 3 or mask.dtype != np.uint8 or not mask.size or np.any(mask > 15)
            or mask.shape[:2] != (len(ARMS), len(seeds)) or np.any(values < 0.)
            or np.any(np.isinf(values)) or np.any(np.isfinite(values) != (BITS[mask] >= 2)[None])):
        raise ValueError('unmatched folds or scores')
    calls = values >= cuts[:, None, :, None]
    valid = BITS[mask] >= 2
    for i, (axis, m) in enumerate(ARMS):
        ok = valid[i]
        n = int(ok.sum())
        both = ok & valid[0] & (mask[i] == mask[0])
        for j, name in enumerate(RULES):
            training = [r['warnings'][j]/r['support'] for r in records]
            raw = calls[j, i]
            held_rates = [raw[seeds == seed].sum()/ok[seeds == seed].sum()
                          for seed in np.unique(seeds) if ok[seeds == seed].any()]
            control = calls[j, 0] & both
            quiet = both & ~control
            endpoint = raw & quiet if m else raw
            if j == 0:
                reference, ref_raw, ref_quiet = endpoint, raw, quiet
            common = quiet & ref_quiet
            denom = int(common.sum())
            gained = endpoint & ~reference
            lost = reference & ~endpoint
            common_diff = int((raw & common).sum())-int((ref_raw & common).sum())
            if m and (np.sum(gained & common)-np.sum(lost & common) != common_diff
                      or np.any(gained & ~common & ref_quiet) or np.any(lost & ~common & quiet)):
                raise ValueError('incompatible endpoint transitions')
            count = int(endpoint.sum())
            yield dict(profile=profile, clock=clock, percentile=percentile, axis=axis, shift_m=m, rule=name,
                       cut_min=round(float(min(cuts[j])), 8), cut_max=round(float(max(cuts[j])), 8),
                       train_min_pct=round(float(min(training))*100, 6),
                       train_max_pct=round(float(max(training))*100, 6),
                       scheduled=ok.size, usable=n, raw=int(raw.sum()),
                       raw_usable_pct=round(100.*int(raw.sum())/n, 6) if n else None,
                       usable_folds=len(held_rates),
                       held_min_pct=round(float(min(held_rates))*100, 6) if held_rates else None,
                       held_max_pct=round(float(max(held_rates))*100, 6) if held_rates else None,
                       matched=int(both.sum()), matched_raw=int((raw & both).sum()),
                       matched_control=int(control.sum()), cleared=int((control & ~raw).sum()),
                       endpoint='new' if m else 'warning', response=count, retained=int((endpoint & reference).sum()),
                       lost=int(lost.sum()), gained=int(gained.sum()),
                       common_quiet=denom if m else None, common_response=int((common & raw).sum()) if m else None,
                       common_reference=int((common & ref_raw).sum()) if m else None,
                       common_difference_pp=round(100.*common_diff/denom, 6) if m and denom else None,
                       gain_control=int((gained & ~common).sum()) if m else None,
                       loss_control=int((lost & ~common).sum()) if m else None,
                       gain_control_only=int((gained & ~common & ref_raw).sum()) if m else None,
                       loss_control_only=int((lost & ~common & raw).sum()) if m else None,
                       gain_common=int((gained & common).sum()) if m else None,
                       loss_common=int((lost & common).sum()) if m else None,
                       scheduled_pct=round(100.*count/ok.size, 6),
                       difference_pp=round(100.*(count-int(reference.sum()))/ok.size, 6),
                       **paired(reference, endpoint, groups, seeds))
