"""Conditional report-age sensitivity. No clock change is inferred from the residual."""
from math import hypot

import numpy as np

from .block_contrast import project
from .lag_sensitivity import adjust
from .onset_refit import estimate


def band(value,velocity,low_ms=-250,high_ms=250):
    """Map a signed interval for the change in report age into a vector segment."""
    if np.shape(value)!=(2,) or np.shape(velocity)!=(2,):
        raise ValueError('expected a single motion measurement')
    left = adjust(value,velocity,low_ms)
    right = adjust(value,velocity,high_ms)
    if low_ms>high_ms:
        raise ValueError('expected increasing lag limits')
    center = .5*(left+right)
    radius = (high_ms-low_ms)*.0005
    nearest = project(center,np.asarray(velocity,float),radius)
    return dict(age_change_ms=[low_ms,high_ms],
                endpoints_right_up_m=[left.tolist(),right.tolist()],
                magnitude_m=[hypot(*nearest),max(hypot(*left),hypot(*right))])


def sensitivity(t,u,p,split,value):
    linked = estimate(t,u,p)['linked']
    if len(linked['when'])!=1 or linked['when'][0]!=split:
        raise ValueError('motion and clock sensitivity refer to different windows')
    v = linked['velocity'][0]
    return dict(apparent_right_up_mps=v.tolist(),timing_only=band(value,v))


def reinterpret(readout,low_ms,high_ms):
    """Apply independent age-change information without mutating the original measurement."""
    if readout.get('status')!='estimated' or readout.get('method')!='persistent':
        raise ValueError('expected an estimated Persistent step')
    return band(readout['right_up_m'],readout['age_sensitivity']['apparent_right_up_mps'],low_ms,high_ms)
