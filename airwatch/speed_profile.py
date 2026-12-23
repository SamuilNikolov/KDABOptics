"""How much constant along-track displacement survives an unknown clock offset?"""
from dataclasses import dataclass
from math import hypot,sqrt,radians

import numpy as np

from .freshness import measure
from .sparse_motion import dot,unit


@dataclass(frozen=True)
class Sample:
    t: float
    offset: float
    scale: float
    speed: float
    distance: float


def observe(fix,axes,exposure):
    """One already-associated optical ray and one unique position update."""
    if not fix.speed or not fix.point or abs(fix.t-exposure)>.065:
        return None
    speed = hypot(*fix.speed)
    raw = measure(fix.point,axes)
    if not 7.<=speed<=90. or raw is None:
        return None
    u = unit(fix.speed)
    direction = tuple(dot(u,a) for a in axes[2:])
    scale = hypot(*direction)
    if scale<.06:
        return None
    offset = dot(direction,raw)/scale+(exposure-fix.t)*speed*scale
    distance = hypot(*(p-e for p,e in zip(fix.point,axes[0])))
    return Sample(fix.t,offset,scale,speed,distance)


def profile(samples,budget=.6,sigma_m=3.,sigma_t=.09,angle_deg=.02,z=3.,drift=False):
    """Profile out one shared lag. Never invert a rank-deficient two-parameter fit."""
    if not (0<=budget<=2 and .1<=sigma_m<=100 and .001<=sigma_t<=1 and
            0<angle_deg<=2 and 1.<=z<=8.):
        raise ValueError('invalid timing or noise setting')
    n = len(samples)
    if n<6:
        return None
    t,y,x,v,d = (np.asarray([getattr(s,k) for s in samples],float)
                 for k in ('t','offset','scale','speed','distance'))
    if not np.isfinite([t,y,x,v,d]).all() or np.min(np.diff(t))<=0 or (x<=0).any():
        raise ValueError('invalid or unordered samples')
    dt = np.abs(t[:,None]-t)
    p = x*v
    # Correlated position errors, independent optical error, jitter, shared
    # angular alignment uncertainty, plus a sampling/model error allowance.
    cov = sigma_m**2*np.exp(-dt/1.90)+sigma_t**2*np.outer(p,p)*np.exp(-dt/.52)
    cov += radians(.01)**2*np.outer(d,d)
    np.fill_diagonal(cov,cov.diagonal()+(radians(angle_deg)*d)**2+.45**2)
    a = np.column_stack((x,-p,y))
    g = a.T@np.linalg.solve(cov,a)
    xx,xb,xy = g[0]
    slope = -xb/xx
    center = xy/xx
    info = max(0.,g[1,1]-xb*xb/xx)
    rhs = g[1,2]-xb*center
    lag = rhs/info if info>1.e-8 else None
    best = min(budget,max(-budget,lag)) if lag is not None else 0.
    residual = max(0.,g[2,2]-xy*center+info*best**2-2*rhs*best)
    scatter = residual/max(n-2,1)
    width = z**2*max(1.,scatter)
    # Intersect the joint quadratic with the allowed clock strip. Endpoints
    # can occur at its edges or at an interior tangent of the ellipse.
    if lag is None:
        low,high = -budget,budget
        points = (low,high)
    else:
        radius = sqrt((lag-best)**2+width/info)
        low,high = max(-budget,lag-radius),min(budget,lag+radius)
        shift = radius*slope/sqrt(slope*slope+info/xx)
        points = [low,high]+[t for t in (lag-shift,lag+shift) if low<=t<=high]
    lower,upper = float('inf'),float('-inf')
    for h in points:
        remaining = width-(h-best)*(info*(h+best)-2*rhs)
        e = sqrt(max(0.,remaining)/xx)
        lower,upper = min(lower,center+slope*h-e),max(upper,center+slope*h+e)
    unprofiled = z*sqrt(max(1.,scatter)/xx)+abs(slope)*budget
    sign = (1 if lower>0 else -1 if upper<0 else 0) if scatter<=2.75 else 0
    baseline = (1 if center>unprofiled else -1 if center < -unprofiled else 0) if scatter<=2.75 else 0
    result = dict(samples=n,span_s=float(t[-1]-t[0]),spread_mps=float(np.ptp(v)),
                displacement_m=float(center+slope*best) if lag is not None or budget==0 else None,
                displacement_interval_m=(float(lower),float(upper)),lag_interval_s=(float(low),float(high)),
                lag_s=float(best) if lag is not None else None,
                constant_speed_ambiguous=lag is None,sign=sign,full_budget_sign=baseline,
                full_budget_interval_m=(float(center-unprofiled),float(center+unprofiled)),
                scatter=float(scatter))
    if drift:
        phase = (t-t[0])/(t[-1]-t[0])
        A = np.column_stack((x,-p*(1.-phase),-p*phase))
        result['drifting_clock'] = affine(A,y,cov,budget,z)
    return result


def affine(a,y,cov,budget,z):
    """Bound distance with two unknown endpoint lags, interpolated in time.

    Enumerate faces of the lag box. For each, find its constrained minimum
    and both tangency points of the likelihood ellipsoid in distance.
    A singular face has a flat direction that continues to a smaller face.
    """
    from itertools import product
    data = np.column_stack((a,y))
    g = data.T@np.linalg.solve(cov,data)
    faces = []
    best = float('inf')
    optimum = None
    deficient = False
    def feasible(x):
        return abs(x[1])<=budget+1.e-7 and abs(x[2])<=budget+1.e-7
    for bounds in product((None,-budget,budget),repeat=2):
        indices = [0]+[i+1 for i,b in enumerate(bounds) if b is None]
        v = np.array([0.,bounds[0] or 0.,bounds[1] or 0.,-1.])
        matrix = g[np.ix_(indices,indices)]
        if np.linalg.cond(matrix)>1.e12:
            deficient |= len(indices)==3
            continue
        inverse = np.linalg.inv(matrix)
        v[indices] = -inverse@(g[indices,:]@v)
        cost = max(0.,float(v@g@v))
        faces.append((v,indices,inverse,cost))
        if feasible(v) and cost<best:
            best, optimum = cost,v
    if optimum is None:
        raise ValueError('no feasible clock fit')
    scatter = best/max(1,len(y)-3)
    cost_limit = best+z*z*max(1.,scatter)
    lo = hi = float(optimum[0])
    for v,indices,inverse,cost in faces:
        if cost>cost_limit:
            continue
        direction = inverse[:,0]*sqrt((cost_limit-cost)/inverse[0,0])
        for side in (-1.,1.):
            point = v.copy()
            point[indices] += side*direction
            if feasible(point):
                lo,hi = min(lo,float(point[0])),max(hi,float(point[0]))
    return dict(displacement_interval_m=(lo,hi),scatter=scatter,
                displacement_m=None if deficient and budget else float(optimum[0]),
                sign=(1 if lo>0 else -1 if hi<0 else 0) if scatter<=2.75 else 0)
