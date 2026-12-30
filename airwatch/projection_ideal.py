"""Conditional discrimination for two known position sequences in correlated Gaussian noise."""
import math

import numpy as np


LAGS = (.1, .5)
NAMES = ('original', 'velocity', 'at_70_mps', 'fixed_25m')
SIGMA = (3., 3., 5.)
RHO = .9**5
HORIZONS = (4, 12)
CHANNELS = ('horizontal', 'xyz')
SCHEDULES = ('received', 'complete')


def differences(current, previous, velocity, lag):
    """Mean differences only. Neither noisy stream is an input to the other."""
    if (lag not in LAGS or current.ndim != 3 or current.shape != previous.shape
            or current.shape[1:] != (12, 3) or velocity.shape != (*current.shape[:-1], 2)
            or not all(np.isfinite(v).all() for v in (current, previous, velocity))):
        raise ValueError('bad trajectory')
    speed = np.linalg.norm(velocity, axis=-1, keepdims=True)
    if np.any(speed < 8.):
        raise ValueError('unreliable horizontal course')
    direction = velocity/speed
    result = np.stack([previous-current]*len(NAMES)).astype(float)
    result[1:, ..., :2] += np.stack((lag*velocity, lag*70.*direction, 25.*direction))
    return result


def innovation_distance(delta, keep, rho=RHO):
    """Return squared distances per coordinate. Indices count scheduled seconds."""
    if (delta.ndim != 4 or delta.shape[1:3] != keep.shape or delta.shape[-1] != 3
            or not delta.size or not np.isfinite(delta).all() or keep.dtype.kind != 'b'
            or not 0. <= rho < 1.):
        raise ValueError('incompatible sequences')
    z = delta/np.array(SIGMA)
    out = np.zeros((*z.shape[:2], 3))
    last = np.zeros_like(out)
    index = np.full(len(keep), -1)
    for j in range(keep.shape[-1]):
        active = keep[:, j]
        a = np.where(index < 0, 0., rho**(j-index))[None, :, None]
        step = z[:, :, j]
        out[:, active] += ((step-a*last)**2/(1.-a*a))[:, active]
        last[:, active] = step[:, active]
        index[active] = j
    return out


def evaluate(delta, received, length):
    """Conditions, schedules, coordinates, histories and nonoverlapping blocks."""
    if (length not in HORIZONS or delta.ndim != 4 or delta.shape[2:] != (12, 3)
            or delta.shape[1:3] != received.shape):
        raise ValueError('incompatible window')
    k, n = delta.shape[:2]
    stacked = delta.reshape(k, -1, length, 3)
    used = received.reshape(-1, length)
    grouped = np.stack((innovation_distance(stacked, used),
                        innovation_distance(stacked, np.ones_like(used))), axis=1)
    if np.any(grouped[:, 0] > grouped[:, 1]+1e-10):
        raise ValueError('extra reports reduced information')
    square = np.stack((grouped[..., :2].sum(-1), grouped.sum(-1)), axis=2)
    distance = np.sqrt(square).reshape(k, 2, 2, n, -1)
    error = np.fromiter((.5*math.erfc(x/math.sqrt(8.)) for x in distance.flat),
                        float, count=distance.size).reshape(distance.shape)
    return distance, error


def describe(tag, data, seeds):
    """The number of jitter and loss histories is constant across the passages."""
    avg = data.reshape(len(seeds), -1).mean(1)
    out = dict(mean=avg.mean(), low=avg.min(), high=avg.max())
    for name, ids in [('passage', np.arange(len(seeds))), ('seed', seeds)]:
        other = [avg[ids != v].mean() for v in np.unique(ids)]
        out['omit_'+name+'_low'] = min(other)
        out['omit_'+name+'_high'] = max(other)
    return {tag+'_'+key: round(100.*float(v), 9) for key, v in out.items()}


def summarize(lag, length, keep, distances, errors, seeds):
    if length not in HORIZONS or keep.ndim != 3:
        raise ValueError('invalid dimensions')
    shape = (len(seeds), len(NAMES), 2, 2, keep.shape[1], 12//length)
    if (lag not in LAGS or length not in HORIZONS or keep.shape != (len(seeds), shape[4], 12)
            or keep.dtype.kind != 'b' or distances.shape != shape or errors.shape != shape
            or len(set(seeds)) < 2 or not np.isfinite(distances).all() or np.any(distances < 0.)
            or not np.isfinite(errors).all() or np.any((errors < 0.) | (errors > .5))):
        raise ValueError('incompatible histories')
    for s, schedule in enumerate(SCHEDULES):
        count = (keep if s == 0 else np.ones_like(keep)).reshape(len(keep), -1, length).sum(-1)
        for k, contrast in enumerate(NAMES):
            for c, channels in enumerate(CHANNELS):
                d = distances[:, k, s, c]
                err = errors[:, k, s, c]
                height = errors[:, k, s, 0]-errors[:, k, s, 1]
                restore = errors[:, k, 0, c]-errors[:, k, 1, c]
                if (np.any(height < -1e-12) or np.any(restore < -1e-12)
                        or np.any(err.reshape(count.shape)[count == 0] != .5)):
                    raise ValueError('inconsistent conditional probabilities')
                yield dict(lag_ms=round(lag*1000), receipts=length, contrast=contrast,
                           schedule=schedule, coordinates=channels, passages=len(seeds),
                           aircraft_seeds=len(set(seeds)), draws=shape[4], sequences=count.size,
                           empty=int((count == 0).sum()), singleton=int((count == 1).sum()),
                           observations=int(count.sum()), median_distance=round(float(np.median(d)), 9),
                           mean_error=float(err.mean()), **describe('correct_pct', 1.-err, seeds),
                           **describe('height_gain_pp', height, seeds), **describe('restore_gain_pp', restore, seeds))
