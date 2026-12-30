"""Paired image differences between added age and a speed-matched horizontal displacement."""
import numpy as np

from .projection_anchors import BITS
from .projection_encounter import code_blocks
from .projection_terms import paired


NAMES = ('original', 'rearward', 'older_horizontal', 'older')
LAG = .1


def treatments(now, older, velocity):
    """Simulation side only. Hold measurement error fixed across all four streams."""
    if (now.ndim == 0 or now.shape != older.shape or now.shape[-1] != 3 or now.shape[:-1] != velocity.shape[:-1]
            or velocity.shape[-1] != 2 or not all(np.isfinite(v).all() for v in (now, older, velocity))):
        raise ValueError('incompatible simulated positions')
    shift, horizontal = now.astype(float), older.astype(float)
    shift[..., :2] -= LAG*velocity
    horizontal[..., 2] = now[..., 2]
    return np.stack((now, shift, horizontal, older)), LAG*np.linalg.norm(velocity, axis=-1)


def paired_vectors(delta, masks):
    if (masks.ndim != 3 or masks.shape[0] != 4 or masks.shape[-1] != 3
            or delta.shape != (*masks.shape, 2)):
        raise ValueError('incompatible input')
    codes = np.array([code_blocks(mask, v) for mask, v in zip(masks, delta)])
    ok = (codes[0] > 0) & (masks == masks[0]).all(0)
    error = np.stack((delta[3]-delta[1], delta[2]-delta[1], delta[3]-delta[2]))
    error[:, ~ok] = np.nan
    np.testing.assert_allclose(error[0], error[1]+error[2], atol=1e-10, rtol=0.)
    return codes, ok, error


def distribution(prefix, values):
    if not values.size or not np.isfinite(values).all():
        raise ValueError('missing values')
    quantiles = np.percentile(values, [0., 50., 95., 100.])
    return {prefix+'_'+k: round(float(x), 9) for k, x in zip(('min', 'median', 'p95', 'max'), quantiles)}


def summarize(profile, masks, codes, ok, error, offsets, groups, seeds):
    if (masks.dtype != np.uint8 or np.any(masks > 15) or ok.dtype.kind != 'b'
            or codes.ndim != 4 or codes.shape[1] != 4 or codes.shape[-1] != 3 or masks.shape != codes.shape
            or ok.shape != codes[:, 0].shape or error.shape != (len(ok), 3, *ok.shape[1:], 2)
            or offsets.shape != (*ok.shape[:2], 12) or not np.isin(codes, (0, 1, 2)).all()
            or np.any((codes > 0) != (BITS[masks] >= 2)) or not np.isfinite(offsets).all()
            or np.any(offsets < 0.) or np.any(~np.isfinite(error) != ~ok[:, None, ..., None])
            or not np.array_equal(ok, ((masks == masks[:, :1]).all(1) & (codes[:, 0] > 0)))):
        raise ValueError('incompatible outcomes')
    a, b, c, d = [ok & (v == 2) for v in codes.transpose(1, 0, 2, 3)]
    use = ok[..., None] & ((masks[:, 0, ..., None] & [1, 2, 4, 8]) > 0)
    distance = offsets[use.reshape(offsets.shape)]
    flags = dict(original_usable=codes[:, 0] > 0, older_usable=codes[:, 3] > 0,
                 original_missing=codes[:, 0] == 0, different_mask=(masks != masks[:, :1]).any(1),
                 matched=ok, original=a, rearward=b, horizontal=c, older=d, either=b | d, both=b & d,
                 neither=ok & ~b & ~d, rearward_only=b & ~d, older_only=d & ~b, changed=b ^ d,
                 original_quiet=ok & ~a, rearward_new=b & ~a, older_new=d & ~a, shared_new=b & d & ~a,
                 either_new=(b | d) & ~a, rearward_cleared=a & ~b, older_cleared=a & ~d,
                 horizontal_flip=b ^ c, height_flip=c ^ d)
    out = dict(profile=profile, clock='shared', lag_ms=round(LAG*1000), recordings=len(ok),
               scheduled=ok.size, contributing_pairs=len(distance),
               **{k: int(v.sum()) for k, v in flags.items()}, **distribution('offset_m', distance))
    for k, v in zip(('total', 'horizontal_motion', 'height'), error.transpose(1, 0, 2, 3, 4)):
        z = v[ok]
        out.update(distribution(k+'_norm', np.linalg.norm(z, axis=-1)))
        for j, axis in enumerate(('x', 'y')):
            out.update(distribution(k+'_'+axis, z[:, j]))
    for tag, orig, other in (('warning', b, d), ('new', b & ~a, d & ~a),
                             ('disagreement', np.zeros_like(ok), b ^ d)):
        out[tag+'_pooled_pp'] = round(float(other.mean()-orig.mean())*100., 6)
        out.update({tag+'_'+k: x for k, x in paired(orig, other, groups, seeds).items()})
    return out
