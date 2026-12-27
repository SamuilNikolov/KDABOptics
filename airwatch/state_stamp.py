"""Sensitivity to a hypothetical timestamp for the position measurement itself.

The stamp must travel with the position. A clock at packet receipt alone does
not provide this measurement. The estimator has no access to true state ages.
"""
from math import isfinite

import numpy as np


def project(point,velocity,epoch,stamp):
    """Move the measured point to the existing comparison time using signed dt."""
    p,v = np.asarray(point,float),np.asarray(velocity,float)
    if (p.shape!=(3,) or v.shape!=(3,) or not np.isfinite(p).all()
            or not np.isfinite(v).all() or not isfinite(epoch)):
        raise ValueError('invalid measurement')
    if stamp is None:
        return p.copy()
    if not isfinite(stamp) or not -.75<=epoch-stamp<=2.:
        raise ValueError('unsupported measurement time')
    return p+v*(epoch-stamp)


class LagFilter:
    """Causal low-pass alternative with a change threshold and short hold."""
    def __init__(self):
        self.previous = self.lag = None

    def observe(self,epoch,stamp):
        if (not isfinite(epoch) or self.previous is not None and epoch<=self.previous
                or stamp is not None and not isfinite(stamp)):
            raise ValueError('invalid timestamp sequence')
        if self.previous is not None and epoch-self.previous>2.25:
            self.lag = None
        self.previous = epoch
        if stamp is not None:
            lag = epoch-stamp
            if self.lag is None or abs(lag-self.lag)>.3:
                self.lag = lag
            else:
                self.lag += .55*(lag-self.lag)
            self.last_observed = epoch
        if self.lag is None or epoch-self.last_observed>2.25:
            self.lag = None
            return None
        return epoch-self.lag
