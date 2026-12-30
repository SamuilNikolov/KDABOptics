"""One-coordinate and two-coordinate warnings on the same recorded residuals."""
import numpy as np

from .projection_anchors import ARMS, BITS
from .projection_terms import CUT, paired


RULES = ('norm', 'horizontal', 'vertical')
MISSING = 255


def flags(x, mask):
    """Bit zero is the norm, bits one and two the two separate axes."""
    if (x.shape != (*mask.shape, 2) or not mask.size or mask.dtype != np.uint8
            or np.any(mask > 15) or np.any(np.isinf(x))
            or np.any(np.isfinite(x) != (BITS[mask] >= 2)[..., None])):
        raise ValueError('bad residual or membership')
    full = np.linalg.norm(x, axis=-1) >= CUT
    a, b = [abs(x[..., j]) >= CUT for j in (0, 1)]
    if np.any((a | b) & ~full):
        raise ValueError('axis outside norm')
    return np.where(BITS[mask] >= 2, full.astype(int)+2*a+4*b, MISSING).astype('u1')


def count(code, mask, control, baseline, shifted, groups, seeds):
    """The control endpoint is raw. Shifted endpoints require a quiet matched control."""
    if (code.shape != mask.shape or baseline.shape != mask.shape or control.shape != mask.shape
            or mask.ndim != 2 or not mask.size):
        raise ValueError('unpaired windows')
    for x, bits in [(code, mask), (control, baseline)]:
        if (x.dtype != np.uint8 or bits.dtype != np.uint8 or np.any(bits > 15)
                or np.any(~np.isin(x, (0, 1, 3, 5, 7, MISSING)))
                or np.any((x != MISSING) != (BITS[bits] >= 2))):
            raise ValueError('invalid warning code')
    if not shifted and (np.any(code != control) or np.any(mask != baseline)):
        raise ValueError('mismatched unshifted evidence')
    valid = code != MISSING
    support = valid & (control != MISSING) & (mask == baseline)
    total = valid.size
    n = int(valid.sum())
    counts = dict(scheduled=total, usable=n, matched=int(support.sum()),
                  norm_only=int((code == 1).sum()), horizontal_only=int((code == 3).sum()),
                  vertical_only=int((code == 5).sum()), both_axes=int((code == 7).sum()))
    for j, rule in enumerate(RULES):
        raw = valid & ((code & (1 << j)) > 0)
        base = support & ((control & (1 << j)) > 0)
        quiet = support & ~base
        event = quiet & raw if shifted else raw
        cleared = base & ~raw
        if not j:
            original, ref_raw, ref_quiet = event, raw, quiet
        common = quiet & ref_quiet
        added = event & ~original
        lost = original & ~event
        # A component can only gain credit by silencing the matched control.
        if (np.any(raw & ~ref_raw) or np.any(ref_quiet & ~quiet)
                or np.any(added & ref_quiet) or np.any(lost & raw)):
            raise ValueError('inconsistent directional result')
        k = int(common.sum())
        difference = int(event.sum())-int(original.sum())
        yield dict(rule=rule, **counts, raw=int(raw.sum()), matched_raw=int((raw & support).sum()),
                   matched_control=int(base.sum()), quiet=int(quiet.sum()), cleared=int(cleared.sum()),
                   endpoint='new' if shifted else 'warning', response=int(event.sum()),
                   retained=int((event & original).sum()), lost=int(lost.sum()), gained=int(added.sum()),
                   common_quiet=k if shifted else None, common_raw=int((raw & common).sum()) if shifted else None,
                   common_difference_pp=round(100.*int((raw & common).sum()-(ref_raw & common).sum())/k, 6)
                   if shifted and k else None,
                   scheduled_pct=round(100.*int(event.sum())/total, 6),
                   usable_pct=round(100.*int(event.sum())/n, 6) if n else None,
                   scheduled_pp=round(100.*difference/total, 6),
                   **paired(original, event, groups, seeds))


def summarize(profile, name, records, groups, seeds):
    def stack(key):
        return np.stack([r[key] for r in records], axis=1)
    masks = stack('masks')
    for field in ('measured', 'reference', 'report'):
        codes = stack(field)
        if codes.shape[0] != (1 if field == 'report' else len(ARMS)):
            raise ValueError('incomplete set of displacements')
        for j, code in enumerate(codes):
            axis, shift = ARMS[j]
            for row in count(code, masks[j], codes[0], masks[0], j > 0, groups, seeds):
                yield dict(profile=profile, clock=name, point=field, axis=axis, shift_m=shift, **row)
