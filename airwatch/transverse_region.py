"""Bound a mean signed transverse discrepancy under a common clock allowance.

The region is a line segment swept by a circular uncertainty disk. This is
a geometric construction. Its radius multiplier requires separate empirical
calibration. No three-dimensional distance or position is inferred.
"""
from collections import deque
import math

import numpy as np

from .displacement import Offset,project


def distance(delta,velocity,bound):
    """Distance from a point to a timing segment centered at the origin."""
    a,b = np.asarray(delta,float),np.asarray(velocity,float)
    if (a.shape!=(2,) or b.shape!=(2,) or not np.isfinite(a).all()
            or not np.isfinite(b).all() or not 0.<=bound<=1.):
        raise ValueError('invalid timing geometry')
    speed2 = float(b@b)
    dt = min(bound,max(-bound,float(a@b)/speed2)) if speed2>0. else 0.
    return math.hypot(*(a-dt*b))


def region(center,velocity,bound,scale,multiplier):
    """Return component and norm envelopes, including all admissible shifts."""
    if not (0.<scale<math.inf and 0.<=multiplier<math.inf and math.isfinite(scale*multiplier)):
        raise ValueError('invalid scale or radius multiplier')
    nearest = distance(center,velocity,bound)
    center = np.asarray(center,float)
    half = bound*np.asarray(velocity,float)
    radius = multiplier*scale
    farthest = max(math.hypot(*(center+half)),math.hypot(*(center-half)))
    extent = np.abs(half)+radius
    return dict(center_m=center.tolist(),velocity_mps=np.asarray(velocity,float).tolist(),
                bound_s=bound,scale_m=scale,radius_m=radius,
                lower_m=max(0.,nearest-radius),upper_m=farthest+radius,
                component_low_m=(center-extent).tolist(),component_high_m=(center+extent).tolist())


def required(row,target):
    """Scorer only. Smallest multiplier that would include a given mean discrepancy."""
    if np.shape(target)!=(2,):
        raise ValueError('expected two signed target components')
    delta = np.subtract(row['center_m'],target)
    return distance(delta,row['velocity_mps'],row['bound_s'])/row['scale_m']


class Envelope:
    """One stable optical association. Reset on gaps, epochs or invalid measurements."""
    def __init__(self,hz=5,sigma=3.,rho=.9,bound=.25):
        self.model = Offset(report_sigma_m=sigma,correlation=rho,clock_bound_s=bound,report_hz=hz)
        self.gap = 1.5/hz
        self.last = -math.inf
        self.key = None
        self.q = deque(maxlen=64)

    def push(self,packet,multiplier=4.,inflation=1.):
        t,obs = packet.stamp,packet.observation
        if not math.isfinite(t) or t<=self.last or not 1.<=inflation<=4.:
            raise ValueError('non-increasing packet or invalid inflation')
        measurement = project(obs,packet.point) if obs is not None and packet.point is not None else None
        key = (packet.epoch,obs['track']) if measurement is not None else None
        if key is None or key!=self.key or t-self.last>self.gap+1.e-7:
            self.q.clear()
        self.last,self.key = t,key
        if measurement is None:
            return None
        model,q = self.model,self.q
        basis,y,d = measurement
        eye = np.asarray(obs['eye_enu'],float)
        if q and np.linalg.norm(q[0][-1]-eye)>.01:
            q.clear()
        q.append((t,basis,y,d,eye.copy()))
        while t-q[0][0]>model.window+1.e-7:
            q.popleft()
        n = len(q)
        span = t-q[0][0]
        if n<model.minimum or span<.9:
            return None
        times,_,vectors,ranges,_ = zip(*q)
        center = np.mean(vectors,axis=0)
        stamps = np.array(times)
        corr = model.rho**(np.abs(stamps[:,None]-stamps[None,:])/.2)
        variance = (model.sigma**2*float(corr.sum())+model.random**2*float(np.dot(ranges,ranges))
                    +(model.fixed*sum(ranges))**2)/n**2
        start = q[0][1]
        drift = np.cross(basis[1],basis[0])-np.cross(start[1],start[0])
        velocity = (basis@drift)*(d/span)
        result = region(center,velocity,model.bound,math.sqrt(variance)*inflation,multiplier)
        return dict(result,first_s=times[0],last_s=t,samples=n,decision_s=packet.available)
