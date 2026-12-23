"""Conservative trajectory score calibration from earlier measurement roughness."""
from collections import deque
import math
from statistics import median

import numpy as np

from .step_evidence import StepHistory

# Median radius for three independent, standard normal components.
MEDIAN3 = 1.5381722544550522


def roughness(a,b,c,sigma=3.,rho=.9):
    """Norm of a middle sample's deviation from a constant-velocity prediction.

    For three uneven times, coefficients are (u, -1, v), with u+v=1.
    Project the assumed per-axis exponential covariance onto these weights.
    Real acceleration can raise this diagnostic. It is not a GNSS error estimate.
    """
    left,right = b.stamp-a.stamp,c.stamp-b.stamp
    if (not 0<left<math.inf or not 0<right<math.inf or not 0<sigma<math.inf or not 0<=rho<1):
        raise ValueError('invalid times or noise assumptions')
    u,v = right/(left+right),left/(left+right)
    p,q = rho**(left/.2),rho**(right/.2)
    variance = u*u+1+v*v-2*u*p-2*v*q+2*u*v*p*q
    if variance<=0:
        raise ValueError('singular noise model')
    x = u*np.asarray(a.point)-np.asarray(b.point)+v*np.asarray(c.point)
    return float(np.linalg.norm(x))/(sigma*math.sqrt(variance)*MEDIAN3)


class PriorScatter:
    """Delay updates past the whole three-fit scan, including both neighbors."""
    def __init__(self,hz):
        model = StepHistory(hz)
        self.lag = model.history.maxlen+2
        self.history = deque()
        self.scales = deque(maxlen=max(30,round(12*hz)))
        self.max_gap = 2.25/hz
        self.last = -math.inf

    def push(self,packet):
        if not math.isfinite(packet.stamp) or packet.stamp<=self.last:
            raise ValueError('expected monotone report times')
        if packet.point is None or packet.stamp-self.last>self.max_gap:
            self.history.clear()
            self.scales.clear()
        self.last = packet.stamp
        if packet.point is None:
            return None
        self.history.append(packet)
        if len(self.history)>self.lag+2:
            self.scales.append(roughness(self.history[0],self.history[1],self.history[2]))
            self.history.popleft()
        if len(self.scales)<12:
            return None
        return min(4.,max(1.,median(self.scales)))


def adjusted(event,prior):
    """Raise the noise floor only. A warm-up uses the original conservative score."""
    if prior is not None and not 1.<=prior<=4.:
        raise ValueError('invalid prior scale')
    current = max(1.,event['scatter'])
    return event['time_score']*(current/max(current,prior or 1.))
