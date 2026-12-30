"""Translation in unweighted coordinates and exposure changes under four frozen rules."""
import numpy as np

from .projection_height import CUT
from .projection_weight import ARMS, BITS, CASES, HEIGHTS, LABELS, MISSING, TIMING, WEIGHT, paired


RULES = ('fixed', *LABELS)
MODES = ('nominal', 'time', 'translation', 'joint')
RADIUS = 1.


def ellipse_distance(x, y, cut):
    """Euclidean distance to x² + (WEIGHT*y)² = cut², from inside or outside."""
    if (x.shape != y.shape or not np.isfinite(cut) or cut <= 0
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError('invalid ellipse inputs')
    # Symmetry lets the nearest point lie in the same quadrant. Parameterize it
    # by (a sqrt(1-t²), b t). The squared distance is convex in 0 <= t <= 1.
    x, y = np.abs(x), np.abs(y)
    a, b = cut, cut/WEIGHT
    lo = np.zeros_like(x, dtype=float)
    hi = np.ones_like(lo)
    for _ in range(54):
        t = .5*(lo+hi)
        derivative = ((b*b-a*a)*t-b*y)*np.sqrt((1.-t)*(1.+t))+a*x*t
        lo, hi = np.where(derivative < 0., t, lo), np.where(derivative < 0., hi, t)
    # Use exact end points in the axial cases, including the vertical vertex.
    t = np.where(y == 0., 0., np.where(x == 0., np.minimum(1., b*y/(b*b-a*a)), .5*(lo+hi)))
    return np.hypot(x-a*np.sqrt((1.-t)*(1.+t)), y-b*t)


def classify(delta, mask, cuts):
    """Code 1 for a warning, bit 1 for persistent warning, bit 2 for persistent quiet."""
    if (mask.ndim != 2 or mask.dtype != np.uint8 or not mask.size or mask.max() > 15
            or delta.shape != (*mask.shape, 2) or np.any(np.isinf(delta))
            or np.any(np.isfinite(delta) != (BITS[mask] >= 2)[..., None])
            or cuts.shape != (4,) or not np.isfinite(cuts).all() or np.any(cuts <= RADIUS)
            or cuts[0] != CUT):
        raise ValueError('invalid residual or cut')
    norm = np.linalg.norm(delta, axis=-1)
    scores = np.stack((norm, norm, abs(delta[..., 0]), np.linalg.norm(delta*[1., WEIGHT], axis=-1)))
    thresholds = cuts[:, None, None]
    warn = scores >= thresholds
    always = scores >= thresholds+RADIUS
    never = scores < thresholds-RADIUS
    # Changing the weighted norm costs at least that much unweighted movement.
    # Only points in this band need the nearest point on the ellipse.
    near = np.isfinite(scores[-1]) & ~always[-1] & ~never[-1]
    if near.any():
        d = ellipse_distance(*delta[near].T, cuts[-1])
        always[-1, near] = warn[-1, near] & (d >= RADIUS)
        never[-1, near] = ~warn[-1, near] & (d > RADIUS)
    return np.where(BITS[mask] >= 2, warn.astype(int)+2*always+4*never, MISSING).astype('u1')


def reduce_choices(mask, codes, starts, nominal):
    """For every timing choice require valid membership in both members of the pair."""
    if (mask.shape[0] != len(CASES) or codes.shape != (len(RULES), *mask.shape)
            or mask.ndim != 2 or mask.dtype != np.uint8 or np.any(mask > 15)
            or not np.isin(codes, (0, 1, 3, 4, MISSING)).all()
            or np.any((codes != MISSING) != (BITS[mask] >= 2))
            or starts.ndim != 1 or not starts.size or starts[0] != 0
            or np.any(np.diff(starts) <= 0) or nominal.shape != starts.shape
            or np.any(nominal < starts) or np.any(nominal >= np.r_[starts[1:], mask.shape[1]])):
        raise ValueError('invalid decision ledger')
    good = (mask == mask[:1]) & (codes[0] != MISSING)

    def series(value):
        return np.stack((value[..., nominal], np.logical_and.reduceat(value, starts, axis=-1)))

    all_ok = series(good)
    support = np.concatenate((all_ok, all_ok))
    warn = np.concatenate((series((codes == 1) | (codes == 3)), series(codes == 3)))
    quiet = np.concatenate((series((codes[:, 0] == 0) | (codes[:, 0] == 4)), series(codes[:, 0] == 4)))
    common = support & quiet[:, 1:].all(axis=1)[:, None]
    raw = warn & support[:, None]
    new = raw & quiet[:, :, None]
    new[:, :, 0] = raw[:, :, 0]
    common_events = raw & common[:, None]
    for v in (support, common, raw, new, common_events):
        if np.any(v[3] & ~(v[1] & v[2])) or np.any((v[1] | v[2]) & ~v[0]):
            raise ValueError('nonmonotone stability')
    return dict(support=support, common=common, raw=raw, response=new, common_events=common_events)


def summarize(profile, name, records, groups, seeds):
    panel = {k: np.stack([r[k] for r in records], axis=-2) for k in records[0]}
    for mode, label in enumerate(MODES):
        for i, (h, arm) in enumerate(CASES):
            axis, shift = ARMS[arm] if not h else ('up', HEIGHTS[h])
            common = panel['common'][mode, i]
            n = int(common.sum())
            support = panel['support'][mode, i]
            for j, rule in enumerate(RULES):
                v = panel['response'][mode, j, i]
                ref = panel['response'][mode, 1, i]
                nominal = panel['response'][0, j, i]
                y = panel['common_events'][mode, j, i]
                z = panel['common_events'][mode, 1, i]
                yield dict(profile=profile, clock=name, mode=label, axis=axis, shift_m=shift, rule=rule,
                           scheduled=v.size, matched=int(support.sum()), raw=int(panel['raw'][mode, j, i].sum()),
                           response=int(v.sum()), scheduled_pct=round(float(100.*v.mean()), 6),
                           nominal=int(nominal.sum()), lost_support=int((nominal & ~support).sum()),
                           lost_margin=int((nominal & support & ~v).sum()),
                           common_quiet=n if shift and j else None, common_response=int(y.sum()) if shift and j else None,
                           common_pct=round(float(100.*y.sum()/n), 6) if shift and j and n else None,
                           common_gain=int((y & ~z).sum()) if shift and j else None,
                           common_loss=int((z & ~y).sum()) if shift and j else None,
                           norm_gain=int((v & ~ref).sum()), norm_loss=int((ref & ~v).sum()),
                           norm_diff_pp=round(100.*(int(v.sum())-int(ref.sum()))/v.size, 6),
                           **paired(ref, v, groups, seeds))
