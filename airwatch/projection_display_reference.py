"""Pair signed aircraft discrepancies before and after optical point substitution."""
import numpy as np

from .projection_anchors import ARMS, BITS


def membership(mask, code, base_mask, base_code):
    if (mask.shape != code.shape or base_mask.shape != mask.shape or base_code.shape != mask.shape
            or mask.ndim != 3 or not mask.size):
        raise ValueError('incompatible paired windows')
    for m, c in ((mask, code), (base_mask, base_code)):
        if (m.dtype != np.uint8 or m.max() > 15 or not np.isin(c, (0, 1, 2)).all()
                or np.any((BITS[m] >= 2) != (c > 0))):
            raise ValueError('invalid report membership or outcome')
    return (mask == base_mask) & (base_code == 1) & (code == 2)


def mean(values):
    return round(float(np.mean(values)), 6) if len(values) else None


def errors(a, b, groups):
    """Absolute error change in metres on pairs, with equal passage sensitivity."""
    delta = abs(b)-abs(a)
    shifts = [delta[groups == g].mean() for g in np.unique(groups)]
    omit = [np.mean(shifts[:j]+shifts[j+1:]) for j in range(len(shifts))] if len(shifts) > 1 else []
    return dict(contributing=len(shifts), delta_mae_m=mean(delta), equal_delta_mae_m=mean(shifts),
                omit_min_m=round(float(min(omit)), 6) if omit else None,
                omit_max_m=round(float(max(omit)), 6) if omit else None)


def summarize(profile, clock, arm, groups, current, base):
    """Use a fixed set for each pair of measurements, even if its warning disappears."""
    if arm not in ARMS:
        raise ValueError('unknown shift')
    axis, shift = arm
    target = shift if axis == 'right' else 0
    mask, far, measured, reference, x, y = current
    base_mask, before, after = base
    new = membership(mask, measured, base_mask, before)
    alt = membership(mask, reference, base_mask, after)
    usable = measured > 0
    groups = np.asarray(groups)
    if (groups.shape != (mask.shape[0],) or far.shape != mask.shape or far.dtype != bool
            or any(k.shape != mask.shape or np.isinf(k).any() or np.any(np.isfinite(k) & ~usable)
                   for k in (x, y)) or np.any(far & ~usable)
            or (not shift and any(not np.array_equal(a, b) for a, b in
                                  zip((mask, measured, reference), base, strict=True)))):
        raise ValueError('unmatched display measurements')
    warned = measured == 2
    substitute = reference == 2
    large = np.abs(x) >= 25.
    same = np.isfinite(x) & np.isfinite(y)
    subsets = {'all': usable, 'warned': warned, 'reference_warned': substitute, 'large_warned': warned & large}
    if shift:
        subsets.update(new=new, reference_new=alt)
    else:
        for label, scope in [('near', ~far), ('flagged', far)]:
            for size, limit in [('large', large), ('small', ~large & np.isfinite(x))]:
                subsets[label+'_'+size] = usable & scope & limit

    for key, select in subsets.items():
        valid = select & same
        a, b = x[valid], y[valid]
        ae, be = a-target, b-target
        ma, mb = abs(a) >= 25., abs(b) >= 25.
        n = int(select.sum())

        def number(flags):
            return int((flags & select).sum())

        def quant(value, q=50):
            return round(float(np.percentile(value, q)), 6) if len(value) else None

        yield dict(profile=profile, clock=clock, axis=axis, shift_m=shift, subset=key,
                   scheduled=mask.size, usable=int(usable.sum()), selected=n, paired=len(a),
                   missing=n-len(a), missing_pct=round(100*(n-len(a))/n, 6) if n else None,
                   measured=number(warned), reference=number(substitute), both=number(warned & substitute),
                   measured_new=number(new), reference_new=number(alt), new_both=number(new & alt),
                   flagged=number(far), large_removed=int((ma & ~mb).sum()),
                   large_retained=int((ma & mb).sum()), large_added=int((~ma & mb).sum()),
                   wrong_measured=int((a*target < 0).sum()) if target else None,
                   wrong_reference=int((b*target < 0).sum()) if target else None,
                   flips=int((a*b < 0).sum()) if target else None,
                   measured_signed_error_m=quant(ae), reference_signed_error_m=quant(be),
                   measured_median_abs_m=quant(abs(ae)), reference_median_abs_m=quant(abs(be)),
                   measured_p90_abs_m=quant(abs(ae), 90), reference_p90_abs_m=quant(abs(be), 90),
                   measured_mae_m=mean(abs(ae)), reference_mae_m=mean(abs(be)),
                   **errors(ae, be, groups[np.nonzero(valid)[0]]))
