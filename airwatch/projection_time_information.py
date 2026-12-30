"""Information in an independent age measurement with a shared Gaussian clock offset."""
import math

import numpy as np

from .projection_ideal import HORIZONS, LAGS, describe


SD_MS = (25, 50, 100, 200, 500)
FRACTION = (0., .5, 1.)


def age_distance(count, lag, sd_ms, common):
    """The offset is common within one sequence. Empty schedules supply no timing information."""
    if (count.dtype.kind not in 'ui' or np.any(count > 12) or np.any(count < 0)
            or not np.isfinite((lag, sd_ms, common)).all() or lag <= 0. or sd_ms <= 0. or not 0. <= common <= 1.):
        raise ValueError('invalid timing measurement')
    variance = common+(1.-common)/np.maximum(1, count)
    return np.where(count > 0, (lag*1000./sd_ms)/np.sqrt(variance), 0.)


def probabilities(distance):
    if not distance.size or not np.isfinite(distance).all() or np.any(distance < 0.):
        raise ValueError('bad separation')
    return np.fromiter((.5*math.erfc(x/math.sqrt(8.)) for x in distance.flat),
                       float, count=distance.size).reshape(distance.shape)


def evaluate(count, position, lag):
    """Integrate over the measurement errors without generating realized timestamps."""
    if (position.shape != count.shape or not position.size or not np.isfinite(position).all()
            or np.any(position < 0.) or np.any(position[count == 0] != 0.)):
        raise ValueError('incompatible position sequences')
    time = np.array([[age_distance(count, lag, sd, share) for share in FRACTION] for sd in SD_MS])
    joint = np.hypot(time, position)
    alone, combined = probabilities(time), probabilities(joint)
    if (np.any(combined > alone+1e-14) or np.any(combined > probabilities(position)+1e-14)
            or np.any(np.diff(combined, axis=1) < -1e-14)
            or np.any(np.diff(combined, axis=0) < -1e-14)):
        raise ValueError('incorrect information ordering')
    return time, alone, combined


def summarize(length, lag, count, position_error, timing_error, joint_error, seeds):
    if (length not in HORIZONS or lag not in LAGS or count.shape != position_error.shape
            or count.ndim != 3 or count.shape[0] != len(seeds) or count.shape[-1]*length != 12
            or timing_error.shape != (len(seeds), len(SD_MS), len(FRACTION), *count.shape[1:])
            or joint_error.shape != timing_error.shape or len(np.unique(seeds)) < 2):
        raise ValueError('incompatible sequences')
    for i, sd in enumerate(SD_MS):
        for j, share in enumerate(FRACTION):
            time, joint = timing_error[:, i, j], joint_error[:, i, j]
            ref = joint_error[:, i, 0]
            row = dict(lag_ms=round(lag*1000), receipts=length, contrast='velocity', schedule='received',
                       coordinates='xyz', sd_ms=sd, shared_variance=share, passages=len(seeds),
                       aircraft_seeds=len(np.unique(seeds)), draws=count.shape[1], sequences=count.size,
                       observations=int(count.sum()), empty=int((count == 0).sum()),
                       timing_error=float(time.mean()), combined_error=float(joint.mean()))
            for label, v in [('position_pct', 1.-position_error), ('timing_pct', 1.-time),
                             ('combined_pct', 1.-joint), ('gain_pp', position_error-joint),
                             ('shared_cost_pp', joint-ref)]:
                row.update(describe(label, v, seeds))
            yield row
