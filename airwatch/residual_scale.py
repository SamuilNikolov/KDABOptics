"""Estimate optical discrepancy scatter over the averaging horizon used for detection."""
from collections import deque
import math
from statistics import median

import numpy as np

from .displacement import project


def ratio(samples,half,sigma=3.,rho=.9,angular_deg=.02,bias_deg=.015):
    """Normalize the distance between two adjacent means by the nominal noise model.

    Each sample contains time, tangent basis, signed report residual and slant
    range. The statistic is related to two-sample Allan deviation. Use the
    median 2D Gaussian radius for robustness, not a Gaussian probability.
    """
    if (half<2 or len(samples)!=2*half or not 0<=rho<1 or sigma<=0
            or angular_deg<0 or bias_deg<0):
        raise ValueError('bad averaging window or noise parameters')
    ts,bases,y,d = zip(*samples)
    stamps = np.asarray(ts)
    values = np.asarray(y)
    ranges = np.asarray(d)
    planes = np.asarray(bases)
    if (np.any(np.diff(stamps)<=0.) or values.shape!=(2*half,2)
            or planes.shape!=(2*half,2,3) or np.any(ranges<=0.)):
        raise ValueError('bad residual samples')
    # Omit the common 1/half factor from the displacement and its standard deviation.
    w = np.ones(2*half)
    w[:half] = -1.
    weighted = planes.reshape(2*half,6)*w[:,None]
    # Half the trace of the ENU covariance projected into the two camera axes.
    correlation = rho**(np.abs(stamps[:,None]-stamps[None,:])/.2)
    variance = .5*sigma**2*float(np.sum(correlation*(weighted@weighted.T)))
    variance += math.radians(angular_deg)**2*float(ranges@ranges)
    variance += (math.radians(bias_deg)*float(w@ranges))**2
    if not 0<variance<math.inf:
        raise ValueError('invalid difference variance')
    result = float(np.linalg.norm(w@values))/math.sqrt(2.*math.log(2.)*variance)
    if not math.isfinite(result):
        raise ValueError('invalid displacement')
    return result


class ResidualScale:
    """Delay estimates until both means precede the entire active detection window.

    Keep a floor of one. Never use a quiet period to lower the nominal threshold.
    Gaps, lost identity or invalid positions clear the estimator. No reference
    geometry, onset or measurement-condition label is used.
    """
    def __init__(self,hz):
        if hz not in (1,2,5,10):
            raise ValueError('unsupported cadence')
        self.window = max(2.,3.4/hz)
        self.half = round(self.window*hz)+1
        self.minimum = max(5,2*self.half)
        self.gap = 1.5/hz
        self.recent = deque()
        self.history = deque(maxlen=2*self.half)
        self.scales = deque(maxlen=max(20,12*hz))
        self.last = -math.inf
        self.key = None

    def push(self,packet):
        t = packet.stamp
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('non-increasing reports')
        obs = packet.observation
        data = project(obs,packet.point) if obs is not None and packet.point is not None else None
        key = (packet.epoch,obs['track']) if data is not None else None
        if key is None or key!=self.key or t-self.last>self.gap:
            self.history.clear()
            self.scales.clear()
            self.recent.clear()
        self.last,self.key = t,key
        if data is None:
            return None
        self.recent.append((t,*data))
        while self.recent and t-self.recent[0][0]>self.window+1.e-7:
            self.history.append(self.recent.popleft())
            if len(self.history)==self.history.maxlen:
                self.scales.append(ratio(self.history,self.half))
        if len(self.scales)<self.minimum:
            return None
        return max(1.,min(4.,median(self.scales)))
