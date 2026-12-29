"""Verify a proposed second-camera reacquisition on earlier first-camera images."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Witness:
    count: int
    span: int
    error: float
    scale: float

    def accepts(self, threshold=.1):
        return self.error <= threshold and self.scale <= .08


def witness(lens, slot, state, observations):
    """Score on the two seconds before the two-second stereo proposal window.

    Inputs are the continuous original first-camera track (slot, x, y, width)
    and an independently fitted candidate state at the current slot.
    """
    if (observations.ndim != 2 or observations.shape[1] != 4
            or state.shape != (2, 3) or not np.isfinite(state).all()):
        raise ValueError('invalid candidate or observations')
    rows = observations[(observations[:, 0] >= slot-120) & (observations[:, 0] < slot)]
    if (not np.isfinite(rows).all() or (rows[:, 3] <= 0).any() or (np.diff(rows[:, 0]) <= 0).any()
            or (rows[:, 0] != np.floor(rows[:, 0])).any()):
        raise ValueError('expected ordered observations with positive widths')
    prior = rows[:, 0] < slot-60
    count = int(prior.sum())
    span = int(np.ptp(rows[prior, 0])) if count else 0
    missing = Witness(count, span, np.inf, np.inf)
    if count < 30 or span < 30 or (~prior).sum() < 30:
        return missing
    pts = state[0]+state[1]*((rows[:, 0]-slot)/30.)[:, None]
    uv, valid = lens.project(pts)
    if not valid.all():
        return missing
    width = rows[:, 3]
    extent = width*np.linalg.norm(pts-lens.eye, axis=1)
    if not np.isfinite(extent).all() or np.any(extent <= 0):
        return missing
    error = np.linalg.norm(uv[prior]-rows[prior, 1:3], axis=1)/width[prior]
    scale = np.abs(np.log(extent[prior]/np.median(extent[~prior])))
    return Witness(count, span, float(np.quantile(error, .9)), float(np.median(scale)))


def accepted(name, proposal, checks, proposals):
    """Only a current or older proposal can influence the reacquisition."""
    s = proposal.slot
    if name in ('bearing', 'tight'):
        return checks[s].accepts(.05 if name == 'tight' else .1)
    if name != 'repeat':
        raise ValueError('unknown policy')
    prior = proposals.get(s-60)
    return bool(prior is not None and prior.key == proposal.key
                and checks[s].accepts() and checks[s-60].accepts())
