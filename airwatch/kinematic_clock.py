"""Single-target lag profiling from velocity changes and a fixed optical station."""
from dataclasses import dataclass
from math import isfinite

import numpy as np

from .gateway_bounds import image_delta
from .gateway_fit import contrasts

GRID = np.linspace(-.68,.68,69)
METHODS = ('bounded','velocity','kinematic','phase')
EXPERIMENTS = METHODS+('pooled','capped')


@dataclass(frozen=True)
class Bearing:
    t: float
    available: float
    ray: tuple


@dataclass(frozen=True)
class Result:
    low: float
    high: float
    estimate: float
    sign: int
    image: bool
    lag: float
    lag_width: float
    scatter: float
    splits: int


def camera_normal(rays,centre,sigma=1.2):
    """Eliminate the unknown 3-D intercept in a constant-acceleration path.

    Each unit ray contributes two transverse constraints. All observations
    must already refer to the same camera and the same target.
    """
    t = np.asarray([r.t-centre for r in rays])
    b = np.asarray([r.ray for r in rays],float)
    if (len(t)<9 or np.ptp(t)<3. or b.shape!=(len(t),3)
            or not np.isfinite(b).all() or not np.isfinite(t).all()
            or np.max(abs(np.linalg.norm(b,axis=1)-1.))>1.e-5 or not .05<=sigma<=100.):
        raise ValueError('need a finite bearing sequence covering at least 3 seconds')
    p = np.eye(3)-b[:,:,None]*b[:,None,:]
    g = np.column_stack((np.ones_like(t),t,.5*t*t))
    h = np.einsum('ia,ib,ijk->ajbk',g,g,p).reshape(9,9)/sigma**2
    if np.linalg.cond(h[:3,:3])>1.e8:
        return None
    eliminate = np.linalg.solve(h[:3,:3],h[:3,3:])
    schur = h[3:,3:]-h[3:,:3]@eliminate
    return .5*(schur+schur.T),eliminate


def profile(times,velocity,active,rays=(),grid=GRID,sigma_v=.60,sigma_image=1.2,phase=False):
    """Profile position, velocity and acceleration at each proposed age step."""
    times,velocity,active,grid = (np.asarray(a,float) for a in (times,velocity,active,grid))
    n = len(times)
    if (n<5 or velocity.shape!=(n,3) or active.shape!=(n,) or grid.ndim!=1 or
            not len(grid) or not .01<=sigma_v<=10. or
            any(not a.size or not np.isfinite(a).all() for a in (times,velocity,active,grid)) or
            np.min(np.diff(times))<=0 or not np.isin(active,[0.,1.]).all()):
        raise ValueError('invalid velocity history or clock grid')
    centre = float(times.mean())
    # The reported velocity is evaluated at the proposed actual state time.
    x = times[None,:]-centre-active[None,:]*grid[:,None]
    v = velocity-velocity.mean(axis=0)
    q = x-x.mean(axis=1,keepdims=True)
    den = np.sum(q*q,axis=1)
    if den.min()<.1:
        raise ValueError('singular history')
    if not rays:
        residual = np.sum(v*v)-np.sum((q@v)**2,axis=1)/den
        return np.maximum(0.,residual)/sigma_v**2,3*n-6
    normal = camera_normal(rays,centre,sigma_image)
    if normal is None:
        return None
    h,eliminate = normal
    lhs = np.broadcast_to(h,(len(grid),6,6)).copy()
    ident = np.eye(3)/sigma_v**2
    lhs[:,:3,:3] += n*ident
    lhs[:,:3,3:] += x.sum(axis=1)[:,None,None]*ident
    lhs[:,3:,:3] += x.sum(axis=1)[:,None,None]*ident
    lhs[:,3:,3:] += (x*x).sum(axis=1)[:,None,None]*ident
    rhs = np.column_stack((np.broadcast_to(velocity.sum(axis=0),(len(grid),3)),
                           x@velocity))/sigma_v**2
    params = np.linalg.solve(lhs,rhs[:,:,None])[:,:,0]
    rss = (velocity**2).sum()/sigma_v**2-np.sum(params*rhs,axis=1)
    if phase:
        # Linearize a common baseline clock offset around the acceleration
        # measured from velocity alone, separately at each proposed step.
        acceleration = (q@v)/den[:,None]
        slope = np.column_stack((n*acceleration,x.sum(axis=1)[:,None]*acceleration))/sigma_v**2
        change = np.linalg.solve(lhs,slope[:,:,None])[:,:,0]
        curvature = n*np.sum(acceleration**2,axis=1)/sigma_v**2-np.sum(change*slope,axis=1)
        grad = (acceleration@velocity.sum(axis=0))/sigma_v**2-np.sum(params*slope,axis=1)
        phase0 = np.clip(-grad/np.maximum(curvature,1.e-9),
                         np.maximum(-.12,-.12-grid),np.minimum(.80,.80-grid))
        rss += 2*phase0*grad+phase0**2*curvature
        params += phase0[:,None]*change
    intercept = -params@eliminate.T
    middle = np.asarray(rays[len(rays)//2].ray)
    distance = intercept@middle
    rss[(distance<75.)|(distance>7000.)] = np.inf
    if not np.isfinite(rss).any():
        return None
    return np.maximum(0.,rss),3*n+2*len(rays)-9-int(phase)


def cost_bank(rows,rays,now,method):
    """Cache velocity and bearing terms shared across displaced position arms."""
    if method not in METHODS or not isfinite(now):
        raise ValueError('invalid model or time')
    usable = [r for r in rows if r.sample.available<=now]
    terms = contrasts([r.sample for r in usable])
    if not terms or now-usable[-1].sample.snapshot>2.75:
        return None
    # Contrasts discard all but the most recent continuous run. The first
    # supported boundary always follows its third sample.
    start = next(i for i,r in enumerate(usable) if r.sample.snapshot==terms[0].left)-2
    live = usable[start:]
    times = [r.sample.fix.t for r in live]
    velocity = [r.sample.fix.speed for r in live]
    camera = []
    if method in ('kinematic','phase'):
        camera = sorted((r for r in rays if r.t<=r.available<=now and times[0]<=r.t<=times[-1]),
                        key=lambda r:r.t)
        if len(camera)<9 or camera[-1].t-camera[0].t<3.:
            return None
    costs = {}
    scatter = 0.
    for term in terms:
        if method=='bounded':
            costs[term.left] = np.zeros_like(GRID)
            continue
        active = [r.sample.snapshot>term.left for r in live]
        outcome = profile(times,velocity,active,camera,phase=method=='phase')
        if outcome is None:
            return None
        rss,dof = outcome
        costs[term.left] = rss
        scatter = min(float(a.min()) for a in costs.values())/dof
    return costs,scatter


def cap_camera(velocity,angular):
    """Limit the influence of a misspecified camera trajectory on profile costs."""
    if velocity is None or angular is None:
        return None
    v,s = velocity
    a,r = angular
    if set(v)!=set(a):
        raise ValueError('inconsistent camera and velocity histories')
    v0 = min(x.min() for x in v.values())
    a0 = min(x.min() for x in a.values())
    merged = {}
    for key in v:
        prior = v[key]-v0
        extra = (a[key]-a0)*max(1.,s)/max(1.,r)-prior
        merged[key] = prior+np.clip(extra,-4.,4.)
    return merged,s


def infer(rows,now,bank,scale=3.75,*,pool=False):
    if bank is None:
        return None
    if not .5<=scale<=10. or not isfinite(now):
        raise ValueError('invalid margin or time')
    costs,scatter = bank
    live = [r for r in rows if r.sample.available<=now]
    terms = contrasts([r.sample for r in live])
    if not terms or set(costs)!={r.left for r in terms}:
        raise ValueError('timing history differs from the fitted history')
    score = np.array([costs[r.left]/max(1.,scatter)-r.rhs**2/r.precision for r in terms])
    j,k = np.unravel_index(np.argmin(score),score.shape)
    ceiling = score[j,k]+scale**2
    lo,hi,lag0,lag1 = np.inf,-np.inf,np.inf,-np.inf
    optics = []
    for t,v in zip(terms,score):
        mask = v<=ceiling
        if not mask.any():
            continue
        z = GRID[mask]
        d = t.rate*z-t.rhs/t.precision
        margin = np.sqrt(np.maximum(0.,ceiling-v[mask])/t.precision)
        # Pad half a lag bin for grid quantization.
        pad = t.rate*.01
        lo = min(lo,float(min(d-margin))-pad)
        hi = max(hi,float(max(d+margin))+pad)
        lag0,lag1 = min(lag0,z[0]),max(lag1,z[-1])
        obs = image_delta(live,t)
        optics.append(None if obs is None else (obs[0]+z[0]*obs[1],obs[0]+z[-1]*obs[1]))
    sign = 1 if lo>0. else -1 if hi<0. else 0
    camera = bool(sign and all(a is not None and min(sign*p for p in a)>2. for a in optics))
    # A flat lag profile has no uniquely preferred point. Use the midpoint
    # of its equally optimal lag values instead of an arbitrary grid edge.
    optimum = GRID[np.isclose(score[j],score[j,k],rtol=0.,atol=1.e-7)]
    lag = float(.5*(optimum.min()+optimum.max()))
    if pool:
        weights = np.exp(-.5*(score[j]-score[j,k]))
        lag = float(GRID@weights/weights.sum())
    estimate = float(terms[j].rate*lag-terms[j].rhs/terms[j].precision)
    return Result(lo,hi,estimate,sign,camera,lag,float(lag1-lag0),scatter,len(optics))


def evaluate(rows,rays,now,models,scale=3.75):
    banks = {}
    def get(key):
        if key not in banks:
            banks[key] = cost_bank(rows,rays,now,key)
        return banks[key]
    output = {}
    for m in models:
        if m=='capped':
            bank = cap_camera(get('velocity'),get('kinematic'))
        else:
            bank = get('velocity' if m=='pooled' else m)
        output[m] = infer(rows,now,bank,scale,pool=m in ('pooled','capped'))
    return output
