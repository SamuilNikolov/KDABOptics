"""Independent third bearing on a displaced stereo estimate. All geometry is local ENU."""
import numpy as np

from .pixel_clock import DRAWS, GRID, RECEIPTS, evaluate, optical, samples, windows

SEED = 508362
MIN_SINE = .005
DEPTH = 12.
STATUS = ('original', 'unavailable', 'missing_ray', 'weak', 'rejected', 'verified')


def norm(x):
    return np.linalg.norm(x, axis=-1)


def unit(x):
    length = norm(x)
    if not np.isfinite(length).all() or (length <= 0).any():
        raise ValueError('invalid bearing')
    return x/length[..., None]


def noise():
    rng = np.random.default_rng(SEED)
    jitter = rng.standard_normal((DRAWS, len(GRID), 2))
    loss = rng.random((DRAWS, len(GRID)))
    return jitter, loss


def observe(truth, eye, focal, jitter, pixels, lag):
    """Sample a delayed third ray. No use of this reference trajectory by the gate."""
    if (truth.shape != (len(GRID), 3) or jitter.shape != (DRAWS, len(GRID), 2)
            or not np.isfinite([focal, pixels, lag]).all() or not np.isfinite(truth).all()
            or pixels < 0. or focal <= 0. or not 0. <= lag <= .1):
        raise ValueError('incompatible virtual camera')
    t = GRID-lag
    positions = np.stack([np.interp(t, GRID, x) for x in truth.T], axis=1)
    center = unit(positions-eye)
    right = unit(np.cross(center, [0., 0., 1.]))
    up = np.cross(right, center)
    u = unit(center+(pixels/focal)*(jitter[..., :1]*right + jitter[..., 1:]*up))
    u[:, t < GRID[0]] = np.nan
    return u


def correction(x, a, c, rays):
    """Signed distance along the A ray to its nearest approach to the observed C ray."""
    if (x.ndim != 2 or x.shape[1] != 3 or rays.ndim != 3 or rays.shape[1:] != x.shape
            or not np.isfinite(x).all() or not np.isfinite(rays).all()
            or not np.allclose(norm(rays), 1., rtol=0., atol=1.e-8)):
        raise ValueError('invalid position or unit rays')
    axis = unit(x-a)
    cross = np.cross(axis, rays)
    sine = norm(cross)
    gradient = np.sum(np.cross(x-c, rays)*cross, axis=-1)
    delta = -gradient/np.maximum(1.e-20, sine**2)
    behind = ((norm(x-a)+delta <= 0.) |
              (((x-c+axis*delta[..., None])*rays).sum(-1) <= 0.))
    delta[(sine < MIN_SINE) | behind] = np.nan
    return delta, axis, sine


def classify(available, extra, delta, observed):
    if (available.shape != extra.shape or (extra & ~available).any() or delta.shape != observed.shape
            or delta.shape[1] != extra.sum() or np.isinf(delta).any() or observed.dtype.kind != 'b'):
        raise ValueError('incompatible recovery mask')
    status = np.broadcast_to(np.where(available, 0, 1), (len(observed), len(extra))).astype('u1')
    status[:, extra] = np.select([~observed, np.isnan(delta), abs(delta) > DEPTH],
                                [2, 3, 4], default=5)
    return status


def evidence(state, radio):
    age, kept, packets, direction = radio
    image, code = optical(state, age, kept)
    _, lo, hi, _ = samples(RECEIPTS-age)
    return packets-image, code, direction, lo, hi


def check(evidence, status):
    error, code, direction, lo, hi = evidence
    if status.shape != (len(code), len(GRID)) or (status >= len(STATUS)).any():
        raise ValueError('missing third-camera status')
    valid = (status == 0) | (status == 5)
    present = np.take_along_axis(valid, lo, axis=1) & np.take_along_axis(valid, hi, axis=1)
    reason = np.where((code == 0) & ~present, 7, code).astype('u1')
    ok = reason == 0
    calls = evaluate(windows(error, ok), windows(direction, ok))
    return reason, calls
