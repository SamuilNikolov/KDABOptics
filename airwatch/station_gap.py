"""Measure silence across anonymous receiver traffic, excluding the target."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Gap:
    left: float
    right: float
    rate: float
    closed: bool

    @property
    def score(self):
        return (self.right-self.left)*self.rate

    @property
    def duration(self):
        # Subtract the mean extra distance to a receipt on each side.
        return max(0.,self.right-self.left-2./self.rate)


def measure(events,now):
    """Events comprise (delivery, capture) pairs from non-target clocks only."""
    data = np.asarray(events,dtype=float)
    if not np.isfinite(now) or data.ndim!=2 or data.shape[1]!=2:
        raise ValueError('expected delivery and capture columns')
    delivered = data[data[:,0]<=now]
    if not np.isfinite(delivered).all() or np.any(delivered[:,1]>delivered[:,0]):
        raise ValueError('invalid receiver clock')
    t = np.sort(delivered[delivered[:,1]>=now-15.,1])
    if len(t)<20 or now-t[0]<3.:
        return None
    # No first interval from the nominal start of the recording. The first
    # visible receipt defines the start of exposure. Include ongoing silence.
    dt = np.diff(t,append=now)
    i = int(dt.argmax())
    return Gap(float(t[i]),float(t[i]+dt[i]),float((len(t)-1)/(now-t[0])),i+1<len(t))
