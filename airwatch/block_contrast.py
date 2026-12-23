"""Causal difference of bearing residual means across adjacent windows at 5 Hz."""
import numpy as np

from .dose_grid import norm

PRE,POST = 8,6
N = PRE+POST
W = np.r_[np.full(PRE,-1./PRE),np.full(POST,1./POST)]
# Position covariance envelope, motion allowance, threshold.
RULES = dict(plain=('limited',0.,4.75),timed=('limited',.25,4.75),
             robust4=('wide',.25,4.),robust45=('wide',.25,4.5),
             robust5=('wide',.25,5.),robust55=('wide',.25,5.5))
LIMITED = ((3.,.4),(3.,.9),(6.,.975))
WIDE = LIMITED+((6.,.4),(6.,.65),(6.,.9))


def variance(dt,scales):
    """For a constant reference frame, variance per component of the mean difference."""
    return np.maximum.reduce([sigma**2*np.einsum('i,nij,j->n',W,rho**dt,W)
                              for sigma,rho in scales])


def project(delta,velocity,bound):
    speed2 = np.sum(velocity**2,axis=-1)
    delta_t = np.sum(delta*velocity,axis=-1)/np.where(speed2>0,speed2,1.)
    return delta-np.clip(delta_t,-bound,bound)[...,None]*velocity


def fit(t,rays,points):
    t,r,p = (np.asarray(v,float) for v in (t,rays,points))
    if (t.ndim!=1 or not N<=len(t)<=512 or r.shape!=(len(t),3) or p.ndim!=3
            or not 1<=len(p)<=256 or p.shape[1:]!=r.shape
            or not all(np.isfinite(v).all() for v in (t,r,p))
            or np.any(np.abs(np.diff(t)-.2)>.04) or np.any(np.abs(norm(r)-1.)>1.e-6)
            or np.any(np.sum(r*p,axis=-1)<=0)):
        raise ValueError('expected contiguous 5 Hz positions and bearings')
    right = np.cross(r,[0.,0.,1.])
    if np.any(norm(right)<1.e-6):
        raise ValueError('undefined horizontal reference')
    right /= norm(right)[:,None]
    basis = np.stack((right,np.cross(right,r)),axis=1)
    residual = np.einsum('ijk,qik->qij',basis,p)
    view = np.lib.stride_tricks.sliding_window_view
    span = view(t,N)
    dt = abs(span[:,:,None]-span[:,None,:])/.2
    dist = view(norm(p),N,axis=1)
    y = view(residual,N,axis=1)
    delta = y@W
    after = y[...,PRE:].mean(axis=-1)
    # The two endpoint rays supply transverse motion even when position
    # reports change abruptly. Reported range still sets the scale.
    drift = r[N-1:]-r[:len(span)]
    velocity = np.einsum('ijk,ik->ij',basis[PRE:PRE+len(span)],drift)
    velocity = velocity[None,:,:]*(np.mean(dist,axis=-1)/(span[:,-1]-span[:,0]))[...,None]
    optical = np.maximum.reduce([np.einsum('qni,nij,qnj->qn',dist*W,rho**dt,dist*W)
                                 for rho in (0.,.95)])*np.radians(.06)**2
    optical += np.radians(.03)**2*(dist@W)**2
    scale = {k:np.sqrt(variance(dt,c)+optical) for k,c in [('limited',LIMITED),('wide',WIDE)]}
    agreement = np.sum(delta*after,axis=-1)>.7*norm(delta)*norm(after)
    return dict(delta=delta,after=after,velocity=velocity,scale=scale,agreement=agreement)


def decide(t,rays,points):
    """One evaluation at a local maximum, released one packet after that maximum.

    Index j uses fits ending at j-2, j-1 and j. A strict increase and a
    non-increase identify the first peak, using no future data beyond j.
    """
    obs = fit(t,rays,points)
    ready = np.arange(len(t))>=N+1
    result = {}
    scores = {}
    for key,(noise,bound,limit) in RULES.items():
        if (noise,bound) not in scores:
            vec = project(obs['delta'],obs['velocity'],bound)
            scores[noise,bound] = norm(vec)/obs['scale'][noise]
        score = scores[noise,bound]
        peak = score[:,1:-1]
        active = np.zeros(points.shape[:2],bool)
        active[:,N+1:] = ((peak>score[:,:-2])&(peak>=score[:,2:])&(peak>=limit)
                          &obs['agreement'][:,1:-1])
        result[key] = active
    return obs,ready,result
