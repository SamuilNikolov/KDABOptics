"""Calibrate camera residual norms on one temporal error model and apply them to another."""
import numpy as np

from .projection_correlation import ARMS, BITS, LEVELS, paired


MISSING = 255
PERCENTILE = 95


def calibrate(mask, residuals, seeds):
    """First axes of scores index evaluation model and displacement, followed by recording."""
    if (mask.ndim != 5 or mask.shape[:3] != (len(LEVELS), len(ARMS), len(seeds))
            or mask.shape[-1] != 3 or not mask.size or mask.dtype != np.uint8 or mask.max() > 15
            or residuals.shape != (*mask.shape, 2) or np.any(np.isinf(residuals))
            or np.any(np.isfinite(residuals) != (BITS[mask] >= 2)[..., None])
            or seeds.ndim != 1 or len(np.unique(seeds)) != 5):
        raise ValueError('incompatible panel')
    if np.any(mask != mask[0, 0]):
        raise ValueError('identical report membership required for transfer contrasts')
    scores = np.linalg.norm(residuals, axis=-1)
    cuts = np.empty((len(LEVELS), len(seeds)))
    records = []
    for held in np.unique(seeds):
        other = np.flatnonzero(seeds != held)
        controls = scores[:, 0][:, other]
        train = controls[:, np.isfinite(controls[0])]
        if not train.shape[1]:
            raise ValueError('no training controls')
        cut = np.quantile(train, PERCENTILE/100., axis=1, method='higher')
        cuts[:, seeds == held] = cut[:, None]
        records.append((held, other, cut, train.shape[1], (train >= cut[:, None]).sum(1)))
    # Axes are training process, evaluation process, displacement, recording, history, block.
    calls = np.where(np.isfinite(scores), scores[None] >= cuts[:, None, None, :, None, None], MISSING)
    return cuts, records, calls.astype('u1')


def summarize(profile, calls, cuts, groups, seeds):
    if (calls.ndim != 6 or calls.shape[:4] != (len(LEVELS), len(LEVELS), len(ARMS), len(groups))
            or calls.shape[-1] != 3 or groups.shape != seeds.shape or cuts.shape != (len(LEVELS), len(seeds))
            or not np.isfinite(cuts).all() or not np.isin(calls, (0, 1, MISSING)).all()
            or np.any((calls != MISSING) != (calls[0, 0, 0] != MISSING))):
        raise ValueError('incompatible decisions')
    support = calls[0, 0, 0] != MISSING
    complete = support.all(-1)
    warn = calls == 1
    diagonal = np.arange(len(LEVELS))
    quiet = support & ~warn[:, :, 0]
    self_quiet = quiet[diagonal, diagonal].all(0)
    for k, evaluation in enumerate(LEVELS):
        common = quiet[:, k].all(0)
        for t, training in enumerate(LEVELS):
            for j, (axis, m) in enumerate(ARMS):
                y, ref = warn[t, k, j], warn[k, k, j]
                current, baseline = quiet[t, k], quiet[k, k]
                both = current & baseline
                outcome = y & current if m else y
                previous = ref & baseline if m else ref
                gain, loss = outcome & ~previous, previous & ~outcome
                eligible = complete & current.all(-1) if m else complete
                prior = complete & baseline.all(-1) if m else complete
                now_hist, old_hist = y.any(-1) & eligible, ref.any(-1) & prior
                rates = [100*y[seeds == seed].sum()/support[seeds == seed].sum()
                         for seed in np.unique(seeds) if support[seeds == seed].any()]
                flags = dict(usable=support, raw=y, control=warn[t, k, 0], quiet=current,
                             event=outcome, previous=previous, gained=gain, lost=loss,
                             complete=complete, complete_eligible=eligible, complete_event=now_hist,
                             complete_gain=now_hist & ~old_hist, complete_loss=old_hist & ~now_hist)
                displaced = dict(both_quiet=both, gain_both=gain & both, loss_both=loss & both,
                                 gain_eligibility=gain & ~both, loss_eligibility=loss & ~both,
                                 common_quiet=common, common_response=y & common)
                yield dict(profile=profile, clock='shared', train_rho=round(training, 5),
                           eval_rho=round(evaluation, 5), axis=axis, shift_m=m,
                           cut_low=round(float(min(cuts[t])), 8), cut_high=round(float(max(cuts[t])), 8),
                           held_folds=len(rates), held_min_pct=round(float(min(rates)), 6) if rates else None,
                           held_max_pct=round(float(max(rates)), 6) if rates else None,
                           scheduled=support.size, histories=complete.size,
                           **{key: int(val.sum()) for key, val in flags.items()},
                           **{key: int(val.sum()) if m else None for key, val in displaced.items()},
                           diagonal_quiet=int(self_quiet.sum()) if m and k == t else None,
                           diagonal_response=int((self_quiet & y).sum()) if m and k == t else None,
                           raw_pct=round(100.*int(y.sum())/int(support.sum()), 6) if support.any() else None,
                           change_pp=round(100.*(int(gain.sum())-int(loss.sum()))/support.size, 6),
                           **paired(previous, outcome, groups, seeds))
