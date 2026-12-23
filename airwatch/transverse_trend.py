"""Causal rate of change of the signed optical/report discrepancy in the moving image plane."""
from collections import deque
import math

import numpy as np

from .displacement import project
from .transverse_region import distance

# A finite set of supporting directions provides a conservative lower bound.
# Include the coordinate axes for the reported component intervals.
_angles = np.arange(32)*math.pi/32
_directions = np.stack((np.cos(_angles),np.sin(_angles)))


def timing(slope, contributions, bound):
    """Lower bounds with a common delay, a single change, or arbitrary jitter.

    A split after any sample permits an independently bounded time shift on
    each side. Projecting onto each direction makes its worst effect the
    sum of the absolute prefix and suffix contributions times the bound.
    """
    m = contributions.sum(axis=0)
    projected = contributions@_directions
    prefix = projected.cumsum(axis=0)
    step = bound*np.max(abs(prefix)+abs(prefix[-1]-prefix),axis=0)
    free = bound*np.sum(abs(projected),axis=0)
    magnitude = abs(slope@_directions)
    constant = distance(slope,m,bound)
    result = dict(common=dict(required_mps=constant, extent_mps=(bound*abs(m)).tolist()))
    for k,limits in [('step',step),('variable',free)]:
        required = min(constant, max(0.,float(np.max(magnitude-limits))))
        result[k] = dict(required_mps=required,extent_mps=limits[[0,16]].tolist())
    return result


def slope_fit(times, bases, residuals, ranges, *, sigma=3., rho=.9, random_deg=.02,
              fixed_deg=.015, bound=.25):
    """Fit a line with free intercept. Clock error is shared across the window.

    The two image axes move with the observed ray. This is not absolute ENU
    velocity. A step or constant world offset can also produce a nonzero trend.
    """
    t, b, y, depth = (np.asarray(v,float) for v in (times,bases,residuals,ranges))
    if (t.ndim!=1 or b.shape!=(len(t),2,3) or y.shape!=(len(t),2) or depth.shape!=t.shape
            or any(not np.isfinite(x).all() for x in (t,b,y,depth))
            or np.any(np.diff(t)<=0.) or np.any(depth<=0.)
            or not all(map(math.isfinite,(sigma,rho,random_deg,fixed_deg,bound)))
            or sigma<=0 or not 0<=rho<1 or min(random_deg,fixed_deg)<0 or not 0<=bound<=1):
        raise ValueError('invalid trend observations')
    if len(t)<6 or t[-1]-t[0]<2.:
        return None
    t = t-t[0]
    centered = t-t.mean()
    weights = centered/(centered@centered)
    slope = weights@y
    # Exact covariance of this linear combination for isotropic ENU noise
    # with exponential temporal correlation, projected onto each local basis.
    corr = rho**(np.abs(t[:,None]-t[None,:])/.2)
    w = (b*weights[:,None,None]).reshape(len(t),6)
    cov = (w.T@(corr@w)).reshape(2,3,2,3).trace(axis1=1,axis2=3)*sigma**2
    random = math.radians(random_deg)**2*np.sum((depth*weights)**2)
    fixed = (math.radians(fixed_deg)*(depth@weights))**2
    scale = math.sqrt(float(np.linalg.eigvalsh(cov)[-1])+random+fixed)
    # Centered chord over approximately one second, clipped at each endpoint.
    # Every ray in this derivative was available by the final exposure.
    rays = np.cross(b[:,1],b[:,0])
    i = np.arange(len(t))
    left = np.minimum(i-1,np.searchsorted(t,t-.5))
    right = np.maximum(i+1,np.searchsorted(t,t+.5,side='right')-1)
    left[0],right[-1] = 0,len(t)-1
    angular = (rays[right]-rays[left])/(t[right]-t[left])[:,None]
    contributions = (weights*depth)[:,None]*np.einsum('ijk,ik->ij',b,angular)
    profiles = timing(slope,contributions,bound)
    motion = contributions.sum(axis=0)
    required = profiles['common']['required_mps']
    return dict(rate_mps=slope.tolist(), clock_slope_mps2=motion.tolist(), scale_mps=scale,
                duration_s=float(t[-1]), samples=len(t), bound_s=bound,
                required_mps=required, score=required/scale, timing=profiles)


def interval(fit, multiplier=4., inflation=1., clock='step'):
    if not 0 < multiplier < math.inf or not 1 <= inflation <= 4:
        raise ValueError('invalid trend uncertainty')
    rate = np.array(fit['rate_mps'])
    radius = fit['scale_mps']*multiplier*inflation
    profile = fit['timing'][clock]
    width = radius+np.array(profile['extent_mps'])
    return dict(low_mps=(rate-width).tolist(), high_mps=(rate+width).tolist(),
                lower_norm_mps=max(0.,profile['required_mps']-radius),
                excludes_zero=profile['required_mps']>radius)


class Trend:
    def __init__(self, hz=5, duration=8., bound=.25):
        if hz not in (1,2,5,10) or not 3<=duration<=30 or duration*hz<5 or not 0<=bound<=1:
            raise ValueError('invalid trend duration, clock or cadence')
        self.hz,self.duration,self.bound = hz,duration,bound
        self.q = deque(maxlen=320)
        self.last,self.key = -math.inf,None

    def push(self, packet):
        t, obs = packet.stamp, packet.observation
        if not math.isfinite(t) or t<=self.last or not t<=packet.available<math.inf:
            raise ValueError('invalid trend timestamps')
        value = project(obs,packet.point) if obs is not None and packet.point is not None else None
        key = (packet.epoch, obs['track']) if value is not None else None
        if key is None or self.key!=key or t-self.last>1.5/self.hz+1.e-7:
            self.q.clear()
        self.last,self.key = t,key
        if value is None:
            return None
        eye = np.asarray(obs['eye_enu'],float)
        if self.q and np.linalg.norm(self.q[0][-1]-eye)>.01:
            self.q.clear()
        self.q.append((t,*value,eye.copy()))
        tolerance = .5/self.hz + 1.e-7
        while t-self.q[0][0]>self.duration+tolerance:
            self.q.popleft()
        if t-self.q[0][0]<self.duration-tolerance:
            return None
        times,bases,y,depth,_ = zip(*self.q)
        result = slope_fit(times,bases,y,depth,bound=self.bound)
        if result is not None:
            result.update(first_s=times[0], last_s=t, decision_s=packet.available)
        return result
