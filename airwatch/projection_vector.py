"""Assess a constant east/north shift from repeated horizontal bearing constraints."""
import numpy as np


FIELDS = ('east_m', 'north_m', 's_max', 's_min', 'target_e_m', 'target_n_m', 'spread_m')


def fit(bearings, z, use):
    """Use only the measured bearings, original signed distances and included reports."""
    if (use.dtype.kind != 'b' or use.ndim < 2 or use.shape[-1] < 2 or not use.size
            or bearings.shape != (*use.shape, 2) or z.shape != use.shape
            or not np.isfinite(z[use]).all()
            or not np.allclose(np.linalg.norm(bearings[use], axis=-1), 1., rtol=0., atol=1e-10)):
        raise ValueError('incompatible bearing measurements')
    # Zero rows preserve the two nonzero singular values, if present.
    design = np.where(use[..., None], bearings[..., ::-1]*[1., -1.], 0.)
    value = np.where(use, z, 0.)
    u, s, vh = np.linalg.svd(design, full_matrices=False)
    n = use.sum(-1)
    rank2 = (n >= 2) & (s[..., 1] > s[..., 0]*np.maximum(2, n)*np.finfo(float).eps)
    rhs = np.einsum('...ij,...i->...j', u, value)
    coeff = np.divide(rhs, s, out=np.full_like(rhs, np.nan), where=rank2[..., None])
    estimate = np.einsum('...ij,...i->...j', vh, coeff)
    return np.concatenate((estimate, np.where((n >= 2)[..., None], s, np.nan)), axis=-1)


def evaluate(bearings, z, mask, offsets):
    """Return three individual fits and a fourth using all reports in a complete replay."""
    n = len(mask)
    if (mask.shape != (n, 3) or mask.dtype != np.uint8 or not n or mask.max() > 15
            or bearings.shape != (n, 12, 2) or z.shape != (n, 12)
            or offsets.shape != bearings.shape or not np.isfinite(offsets).all()):
        raise ValueError('invalid report history')
    present = (mask[..., None] & [1, 2, 4, 8]) != 0
    if not np.array_equal(np.isfinite(z), present.reshape(n, 12)):
        raise ValueError('mask and distances disagree')
    valid = present.sum(-1) >= 2
    included = present & valid[..., None]
    pooled = present.reshape(n, 12) & valid.all(1)[:, None]
    blocks = fit(bearings.reshape(n, 3, 4, 2), z.reshape(n, 3, 4), included)
    full = fit(bearings, z, pooled)

    # Simulation annotations enter only after the fit.
    def annotate(raw, keep, truth):
        size = keep.sum(-1)
        avg = (keep[..., None]*truth).sum(-2)/np.maximum(size[..., None], 1)
        spread = np.where(keep, np.linalg.norm(truth-avg[..., None, :], axis=-1), 0.).max(-1)
        data = np.concatenate((raw, avg, spread[..., None]), axis=-1)
        return np.where((size >= 2)[..., None], data, np.nan)

    annotated = annotate(blocks, included, offsets.reshape(n, 3, 4, 2))
    return np.concatenate((annotated, annotate(full, pooled, offsets)[:, None, :]), axis=1)


def quantile(values, q=50):
    return round(float(np.percentile(values, q)), 6) if len(values) else None


def summarize(profile, name, arm, current, base, passages, seeds):
    masks, values = current
    control, reference = base
    if (masks.shape != control.shape or values.shape != reference.shape or masks.ndim != 3
            or masks.shape[-1] != 3 or values.shape != (*masks.shape[:2], 4, len(FIELDS))
            or passages.shape != (len(masks),) or seeds.shape != passages.shape):
        raise ValueError('unpaired panels')
    available = np.isfinite(values[..., :3, 2])
    complete = available.all(-1)
    if not np.array_equal(complete, np.isfinite(values[..., 3, 2])):
        raise ValueError('wrong encounter support')
    defined = np.isfinite(values[..., 0])
    errors = np.linalg.norm(values[..., :2]-values[..., 4:6], axis=-1)
    all_fits = defined.all(-1)
    better = errors[..., 3][all_fits] < np.median(errors[..., :3][all_fits], axis=1)
    rows = []
    for mode, index in [('blocks', slice(0, 3)), ('encounters', slice(3, 4))]:
        use = defined[..., index] & complete[..., None]
        match = (masks == control)
        if mode == 'encounters':
            match = match.all(-1, keepdims=True)
        pair = use & match & np.isfinite(reference[..., 3, 2, None]) & np.isfinite(reference[..., index, 0])
        x = values[..., index, :][use]
        err = errors[..., index][use]
        cond = x[:, 2]/x[:, 3]
        paired = values[..., index, :][pair]
        diff = paired[:, :2]-reference[..., index, :2][pair]-paired[:, 4:6]
        change_error = np.linalg.norm(diff, axis=-1)
        side = (x[:, :2]*x[:, 4:6]).sum(-1)
        directional = (np.linalg.norm(x[:, 4:6], axis=-1) > 0) & (np.linalg.norm(x[:, :2], axis=-1) > 0)
        row = dict(profile=profile, clock=name, axis=arm[0], shift_m=arm[1], fit=mode,
                   histories=complete.size, empty=int((~available.any(-1)).sum()),
                   partial=int((available.any(-1) & ~complete).sum()), complete=int(complete.sum()),
                   eligible=int(complete.sum())*use.shape[-1], estimated=len(x),
                   singular=int(complete.sum())*use.shape[-1]-len(x), matched=len(paired),
                   direction_defined=int(directional.sum()) if arm[1] else None,
                   correct_half=int((side[directional] > 0).sum()) if arm[1] else None,
                   condition_median=quantile(cond), condition_p90=quantile(cond, 90),
                   error_median_m=quantile(err), error_p90_m=quantile(err, 90),
                   difference_error_median_m=quantile(change_error) if arm[1] else None,
                   difference_error_p90_m=quantile(change_error, 90) if arm[1] else None,
                   max_spread_m=quantile(x[:, 6], 100), four_fits=len(better),
                   pooled_better=int(better.sum()))
        for label, groups in [('passage', passages), ('seed', seeds)]:
            group = np.broadcast_to(groups[:, None, None], use.shape)[use]
            omitted = [quantile(err[group != g]) for g in np.unique(groups) if np.any(group != g)]
            row[label+'_omissions'] = len(omitted)
            row[label+'_low_m'] = min(omitted, default=None)
            row[label+'_high_m'] = max(omitted, default=None)
        rows.append(row)
    return rows
