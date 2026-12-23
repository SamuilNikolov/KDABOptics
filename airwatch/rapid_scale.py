"""Causal position uncertainty estimates for a sudden change in packet noise."""
from collections import deque
import math
from statistics import median

from .prior_scatter import PriorScatter, roughness
from .transverse_region import Envelope, distance, region

METHODS = ('nominal','roughness','sustained','fast','peak','buffered')


class RecentScatter:
    """Track a short median and a decaying peak of local trajectory roughness.

    This includes the current packet. A single step affects two consecutive
    triples. A longer run of bad reports can mask a true shift. Always keep
    the original position estimates available for comparison.
    """
    def __init__(self, hz=5):
        if hz!=5:
            raise ValueError('calibrated only for five reports per second')
        self.samples = deque(maxlen=3)
        self.values = deque(maxlen=10)
        self.prior = PriorScatter(hz)
        self.peak = 1.
        self.last = -math.inf

    def push(self, packet):
        t = packet.stamp
        if packet.point is None or not self.last<t<math.inf:
            raise ValueError('missing or nonmonotone position')
        if t-self.last>.3+1.e-7:
            self.__init__()
        self.last = t
        r = self.prior.push(packet)
        self.samples.append(packet)
        if len(self.samples)==3:
            self.values.append(roughness(*self.samples))
        quick = None if len(self.values)<6 else min(4.,max(1.,median(self.values)))
        self.peak = max(1., self.peak-.05, quick or 1.)
        sustained = r or 2.
        fast = max(r or 1., quick or 2.)
        peak = max(sustained,self.peak)
        return dict(nominal=1.,roughness=r,sustained=sustained,fast=fast,
                    peak=peak,buffered=min(4.,1.15*peak))


class Rapid:
    def __init__(self, hz=5):
        self.geometry = Envelope(hz,bound=.25)
        self.scale = RecentScatter(hz)
        self.votes = dict.fromkeys(METHODS,0)

    def push(self, packet):
        obs = self.geometry.push(packet,4.)
        if len(self.geometry.q)<=1:
            self.scale = RecentScatter()
        if obs is None:
            self.votes = dict.fromkeys(METHODS,0)
        if not self.geometry.q:
            return None
        factors = self.scale.push(packet)
        if obs is None:
            return None
        required = distance(obs['center_m'],obs['velocity_mps'],obs['bound_s'])
        score = required/obs['scale_m']
        for name,factor in factors.items():
            self.votes[name] = self.votes[name]+1 if factor is not None and score>4.*factor else 0
        return dict(geometry=obs, score=score, factors=factors, votes=self.votes.copy())


def project(packet, row, name):
    if name not in METHODS:
        raise ValueError('invalid rapid scale method')
    if row is None:
        from .startup_region import project as baseline
        return baseline(packet,None,'nominal')
    x = row['factors'][name]
    if x is None:
        return dict(status='calibrating')
    obs = row['geometry']
    a = region(obs['center_m'],obs['velocity_mps'],obs['bound_s'],obs['scale_m']*x,4.)
    return dict(a,status='measured',persistent=row['votes'][name]>=2,method=name,
                track=packet.observation['track'],epoch=packet.epoch,inflation=x,
                multiplier=4.,samples=obs['samples'],first_s=obs['first_s'],
                last_s=obs['last_s'],exposure_s=obs['decision_s'])
