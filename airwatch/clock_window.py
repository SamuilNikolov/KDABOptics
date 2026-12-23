"""Clock-tolerant conditional lower bounds with no track assignment or velocity input."""
from dataclasses import dataclass

import numpy as np

from .sight_envelope import MAX_AGE,triples

CLOCK = .25
SPEED = 90.
ANGLE = .12
GRID = np.linspace(-CLOCK,CLOCK,51)
COST = SPEED*np.diff(GRID).max()*.5
MINIMUM = 10
TRIM = dict(trim2=2,trim5=5)
METHODS = ('single','nearest',*TRIM)
NOISE = (12,18,24)


@dataclass(frozen=True)
class Window:
    stamps: np.ndarray
    release: np.ndarray
    index: np.ndarray
    relative: np.ndarray
    valid: np.ndarray
    first: np.ndarray
    slot: np.ndarray
    time_cost: np.ndarray
    early: np.ndarray


def prepare(stamps,exposures,observed):
    """Build closed timing windows. Only availability and timestamps enter."""
    t,f = (np.asarray(v,float) for v in (stamps,exposures))
    ok = np.asarray(observed)
    if (ok.shape!=f.shape or ok.dtype!=bool or any(
            v.ndim!=1 or not len(v) or not np.isfinite(v).all() or np.any(np.diff(v)<=0.) for v in (t,f))):
        raise ValueError('expected ordered clock samples')
    left = np.searchsorted(f,t-CLOCK)
    right = np.searchsorted(f,t+CLOCK,side='right')
    first = np.searchsorted(f,t)
    end = np.searchsorted(f,t+CLOCK)
    if np.any(end>=len(f)):
        raise ValueError('future exposure not available yet')
    # Sort nonempty frames to the front, preserving chronological order.
    width = max(MINIMUM,int((right-left).max()))
    if width>256:
        raise ValueError('unsupported frame rate')
    ix = left[:,None]+np.arange(width)
    visible = (ix<right[:,None])&ok[np.minimum(ix,len(f)-1)]
    size = visible.sum(axis=1)
    valid = np.arange(width)<size[:,None]
    index = np.where(valid,np.sort(np.where(visible,ix,len(f)),axis=1),0)
    rel = np.where(valid,f[index]-t[:,None],np.inf)
    # The extreme Voronoi cells extend to the edges of the entire admissible clock interval.
    mid = (rel[:,:-1]+rel[:,1:])*.5
    edge = np.pad(np.minimum(mid,CLOCK),((0,0),(1,1)),constant_values=CLOCK)
    edge[:,0] = -CLOCK
    cost = SPEED*np.maximum(abs(edge[:,:-1]-rel),abs(edge[:,1:]-rel))
    slot = ((index<first[:,None])&valid).sum(axis=1)
    early = ok[first]&(f[first]-t<=MAX_AGE+1.e-8)
    return Window(t,f[end],index,rel,valid,first,np.where(early,slot,0),cost,early)


def camera(frames,eye):
    """Use every measured direction in the fixed camera without a position-directed cut."""
    eye = np.asarray(eye,float)
    if eye.shape!=(3,) or not np.isfinite(eye).all():
        raise ValueError('expected a fixed camera center')
    rays = []
    for f in frames:
        u = []
        for o in f['observations']:
            v = np.asarray(o['ray_enu'],float)
            if (not np.array_equal(eye,o['eye_enu']) or v.shape!=(3,) or not np.isfinite(v).all()
                    or abs(np.linalg.norm(v)-1.)>1.e-6):
                raise ValueError('invalid fixed-camera direction')
            u.append(v/np.linalg.norm(v))
        rays.append(np.asarray(u).reshape(-1,3))
    return np.array([f['t'] for f in frames],float),rays


def minimum_distance(window,rays,points):
    """Minimize the angularly expanded line distance over all candidates in each exposure."""
    p = np.asarray(points,float)
    if p.ndim!=3 or p.shape[1:]!=(len(window.stamps),3) or not np.isfinite(p).all():
        raise ValueError('expected case by packet by ENU')
    q,j = np.nonzero(window.valid)
    dirs = [rays[k] for k in window.index[q,j]]
    result = np.full((len(p),*window.index.shape),np.inf)
    if not dirs:
        return result
    counts = np.array([len(u) for u in dirs])
    if np.any(counts==0):
        raise ValueError('missing direction')
    u = np.concatenate(dirs)
    x = p[:,np.repeat(q,counts)]
    # sin(theta-epsilon) for the acute angle to the infinite line.
    e = np.radians(ANGLE)
    lower = np.maximum(0.,np.linalg.norm(np.cross(x,u),axis=2)*np.cos(e)-
                       np.abs(np.einsum('nki,ki->nk',x,u))*np.sin(e))
    result[:,q,j] = np.minimum.reduceat(lower,np.cumsum(counts)-counts,axis=1)
    return result


def bounds(window,minimum):
    """Lower endpoints before subtracting the report error tolerance."""
    z = np.asarray(minimum,float)
    good = window.valid
    if (z.ndim!=3 or z.shape[1:]!=good.shape or not np.isfinite(z[:,good]).all()
            or np.any(z[:,good]<0.)):
        raise ValueError('invalid frame residuals')
    i = np.arange(len(window.stamps))
    offset = window.relative[i,window.slot]
    single = z[:,i,window.slot]-np.where(window.early,SPEED*(CLOCK+offset),0.)
    answer = dict(single=np.where(window.early,single,np.nan))
    eligible = good.sum(axis=1)>=MINIMUM
    finite = np.where(good,z,0.)
    closest = np.min(np.where(good,finite-window.time_cost,np.inf),axis=-1)
    answer['nearest'] = np.where(eligible,closest,np.nan)
    # Score all admissible times. An absent exposure never raises an order statistic.
    cost = SPEED*abs(window.relative[:,None,:]-GRID[:,None])
    stack = finite[:,:,None,:]-cost
    kth = [-v-1 for v in TRIM.values()]
    stack.partition(kth,axis=-1)
    for (k,_),j in zip(TRIM.items(),kth,strict=True):
        low = np.min(stack[...,j],axis=-1)-COST
        answer[k] = np.where(eligible,low,np.nan)
    return answer


def infer(stamps,points,eye,frames):
    times,rays = camera(frames,eye)
    w = prepare(stamps,times,np.array([len(r)>0 for r in rays]))
    return w,bounds(w,minimum_distance(w,rays,np.asarray(points,float)-eye))


def detect(stamps,lo,noise):
    if noise not in NOISE:
        raise ValueError('unknown tolerance')
    low = np.maximum(0.,lo-noise)
    vote = triples(stamps,low>0.)
    return low,np.where(vote.any(axis=-1),vote.argmax(axis=-1),-1)
