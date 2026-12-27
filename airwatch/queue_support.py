"""Estimate whether a receiver interruption is consistent with the target's clock."""
from dataclasses import dataclass
import math

import numpy as np

from .station_gap import measure

RULES = ('raw','naive','veto','mean','firm','skeptical')
DELAYS = np.arange(1,81,dtype=float)/100.
CYCLES = np.arange(1,11,dtype=float)


def density(dt):
    """Inter-receipt density under a nominal 2 Hz clock and missed cycles."""
    y = np.asarray(dt,float)[...,None]
    residual = y-.5*CYCLES
    p = .8*.2**(CYCLES-1.)
    def noise(sd):
        return np.exp(-.5*(residual/sd)**2)/(np.sqrt(2.*np.pi)*sd)
    regular = noise(.05)
    renewal = noise(.09*np.sqrt(CYCLES))
    return .0001+((.65*regular+.35*renewal)*p).sum(axis=-1)


@dataclass(frozen=True)
class Evidence:
    odds: float
    lag: float

    def probability(self,prior):
        if not 0.<prior<1.:
            raise ValueError('expected probability strictly between zero and one')
        return self.odds*prior/(1.-prior+self.odds*prior)


def support(gap,target,now):
    """Integrate over delay and interruption start using delivered timestamps.

    The endpoints of the background silence bracket the suspected delay.
    For each possible change of duration d, a start time is admissible only
    inside an empty subinterval of the target receipts of width at least d.
    """
    if (not gap.closed or not math.isfinite(now) or not gap.left<gap.right<=now
            or not 0.<gap.rate<1.e6):
        raise ValueError('invalid interruption')
    visible = sorted({t for a,t in target if a<=now and gap.left-4.<=t<=gap.right+4.})
    if len(visible)<2 or visible[0]>gap.left or visible[-1]<gap.right:
        return None
    width = gap.right-gap.left
    d = DELAYS[DELAYS<width]
    if not len(d):
        return None
    # A locally Poisson background with one gap gives an endpoint density
    # proportional to exp(-rate*(width-d)) at any permissible start time.
    w = np.exp(gap.rate*(d-d[-1]))
    mass = np.zeros_like(d)
    for a,b in zip(visible[:-1],visible[1:],strict=True):
        overlap = min(b,gap.right)-max(a,gap.left)
        if overlap<=0.:
            continue
        # Only the gap-crossing renewal interval changes under this hypothesis.
        mass += np.maximum(0.,overlap-d)*density(b-a-d)/density(b-a)
    mass *= w
    if mass.sum()==0.:
        return Evidence(0.,0.)
    return Evidence(float(mass.sum()/(w@(width-d))),float(mass@d/mass.sum()))


class Clock:
    """One clock per short episode. Do not revisit emitted position reports."""
    def __init__(self,cut):
        if not 0.<cut<100.:
            raise ValueError('invalid gap threshold')
        self.cut = cut
        self.gap = self.evidence = None
        self.epoch = self.now = -math.inf

    def update(self,epoch,now,background,target):
        if (not math.isfinite(epoch) or not math.isfinite(now) or epoch<=self.epoch
                or now<self.now or not 0.<=now-epoch<=3.):
            raise ValueError('invalid report timing')
        self.epoch,self.now = epoch,now
        out = dict.fromkeys(RULES,0.)
        if self.gap is None:
            g = measure(background,now)
            if g is None or not g.closed or g.score<=self.cut:
                return out
            self.gap = g
        g = self.gap
        if epoch<(g.left+g.right)/2.:
            return out
        out['naive'] = min(.8,g.duration)
        if not any(a<=now and g.left+.04<t<g.right-.04 for a,t in target):
            out['veto'] = out['naive']
        if self.evidence is None:
            self.evidence = support(g,target,now)
        if self.evidence is not None:
            e = self.evidence
            p = e.probability(.5)
            out.update(mean=p*e.lag,firm=e.lag if p>=.8 else 0.,
                       skeptical=e.lag*e.probability(.10))
        return out
