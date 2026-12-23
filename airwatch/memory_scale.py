"""Correct the roughness radius for short-lived report errors on one 5 Hz optical link."""
from collections import deque
from statistics import median

import numpy as np

from .prior_scatter import MEDIAN3, roughness
from .rapid_scale import Rapid
from .transverse_region import region

LAG, HISTORY, DELAY = 5, 50, 10
START = 2*LAG + HISTORY + DELAY - 1
MARGINS = dict(direct=0., moderate=.10, cautious=.20)
GATES = dict(screened=2.25, strict=2.50)
ADAPTIVE = (*MARGINS,*GATES)
METHODS = ('nominal','fast','peak',*ADAPTIVE)


def table():
    """AR(1) interpolation geometry for nominal 200 ms spacing and an 11-report mean."""
    rho = np.arange(91)/100.
    def scale(lag):
        a = rho**lag
        return np.sqrt(1.5-2*a+.5*a**2)
    t = np.arange(11)
    length = np.abs(t[:,None]-t)
    smooth = np.sqrt(np.mean(rho[:,None,None]**length,axis=(1,2)))
    ratio = scale(LAG)/scale(1)
    transfer = smooth/scale(1)
    return ratio/ratio[-1], transfer/transfer[-1]


RATIO, TRANSFER = table()


def relief(ratio,margin):
    # A higher ratio is more compatible with persistent errors. Retain at
    # least a quarter of Peak's inflation and never go below nominal.
    return np.maximum(.25,np.interp(ratio+margin,RATIO,TRANSFER))


def guarded_ratio(short,long):
    return long/short if short>1.e-6 else 1.


class Memory:
    """Use only paired triples ending at least ten packets before this report."""
    def __init__(self):
        self.history = deque(maxlen=2*LAG+1)
        self.short = deque(maxlen=HISTORY+DELAY)
        self.long = deque(maxlen=HISTORY+DELAY)
        self.minimum = 0.

    def push(self,packet):
        q = self.history
        q.append(packet)
        if len(q)<q.maxlen:
            return None
        self.short.append(roughness(q[-3],q[-2],q[-1]))
        self.long.append(roughness(q[0],q[LAG],q[-1]))
        if len(self.short)<self.short.maxlen:
            return None
        short = list(self.short)[:HISTORY]
        self.minimum = min(median(short[:HISTORY//2]), median(short[HISTORY//2:]))
        return guarded_ratio(median(short),median(list(self.long)[:HISTORY]))


class Monitor:
    """Apply the same vote and reset rules to the original and corrected radii."""
    def __init__(self):
        self.rapid = Rapid()
        self.history = Memory()
        self.votes = dict.fromkeys(ADAPTIVE,0)

    def push(self,packet):
        row = self.rapid.push(packet)
        q = self.rapid.geometry.q
        if len(q)<=1:
            self.history = Memory()
        ratio = self.history.push(packet) if q else None
        if row is None:
            self.votes = dict.fromkeys(ADAPTIVE,0)
            return None
        row['memory_ratio'] = ratio
        peak = row['factors']['peak']
        for name in ADAPTIVE:
            x = peak
            if ratio is not None:
                if name in GATES:
                    if self.history.minimum>=GATES[name] and ratio<=.80:
                        x = max(1.,peak*.45)
                else:
                    x = max(1.,peak*float(relief(ratio,MARGINS[name])))
            self.votes[name] = self.votes[name]+1 if row['score']>4.*x else 0
            row['factors'][name] = x
        row['votes'].update(self.votes)
        return row


def project(packet,row,method):
    if method not in METHODS:
        raise ValueError('unknown scale policy')
    if row is None:
        from .startup_region import project as fallback
        return fallback(packet,None,'nominal')
    f = row['factors'][method]
    g = row['geometry']
    a = region(g['center_m'],g['velocity_mps'],g['bound_s'],g['scale_m']*f,4.)
    return dict(a,status='measured',persistent=row['votes'][method]>=2,method=method,
                track=packet.observation['track'],epoch=packet.epoch,inflation=f,
                multiplier=4.,samples=g['samples'],first_s=g['first_s'],
                last_s=g['last_s'],exposure_s=g['decision_s'],memory_ratio=row['memory_ratio'])


def history(t,p):
    """Vector equivalent on contiguous histories with dimensions series, time, ENU."""
    q,n,_ = p.shape
    result = np.ones((q,n))
    minimum = np.zeros((q,n))
    if n<=START:
        return result,minimum
    def running(step):
        j = np.arange(2*LAG,n-DELAY)
        left,right = t[j-step]-t[j-2*step],t[j]-t[j-step]
        u,v = right/(left+right),left/(left+right)
        a,b = .9**(left/.2),.9**(right/.2)
        var = u*u + 1 + v*v - 2*u*a - 2*v*b + 2*u*v*a*b
        delta = p[:,j-2*step]*u[:,None]-p[:,j-step]+p[:,j]*v[:,None]
        scales = np.linalg.norm(delta,axis=2)/(3.*np.sqrt(var)*MEDIAN3)
        blocks = np.lib.stride_tricks.sliding_window_view(scales,HISTORY,axis=1)
        if step==1:
            minimum[:,START:] = np.minimum(np.median(blocks[:,:,:HISTORY//2],axis=2),
                                           np.median(blocks[:,:,HISTORY//2:],axis=2))
        return np.median(blocks,axis=2)
    short = running(1)
    np.divide(running(LAG),short,out=result[:,START:],where=short>1.e-6)
    return result,minimum


def ratios(t,p):
    return history(t,p)[0]


def extend(t,points,observed):
    """Add corrected radii after dose_grid.compare has validated the contiguous inputs."""
    values,minimum = history(t,points)
    peak = observed['rules']['peak']['radius']
    for name in ADAPTIVE:
        if name in GATES:
            factor = np.where((values<=.80)&(minimum>=GATES[name]),.45,1.)
        else:
            factor = relief(values,MARGINS[name])
        radius = np.maximum(4.*observed['scale'],peak*factor)
        vote = (observed['nearest']>radius)&observed['valid']
        active = vote.copy()
        active[:,0] = False
        active[:,1:] &= vote[:,:-1]
        observed['rules'][name] = dict(radius=radius,active=active)
    return values
