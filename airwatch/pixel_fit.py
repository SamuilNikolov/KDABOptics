"""Fit motion directly to sparse, simultaneous stereo samples."""
import numpy as np

from .pair_motion import intersect


def fit(times,xyz,queries,*,guard=False):
    t,p,q=(np.asarray(x,float) for x in (times,xyz,queries))
    if (t.ndim!=1 or p.shape!=(len(t),3) or q.ndim!=1 or
            not all(np.isfinite(x).all() for x in (t,p,q)) or np.any(np.diff(t)<=0)):
        raise ValueError('expected finite monotonically ordered samples')
    out=np.full((len(q),2,3),np.nan)
    spans=np.zeros((len(q),len(t)),bool)
    for i,center in enumerate(q):
        window=np.abs(t-center)<=2.2
        dt=t[window]-center
        if (len(dt)<32 or np.min(abs(dt))>.1 or
                np.sum(dt<-.35)<8 or np.sum(dt>.35)<8):
            continue
        A=np.column_stack((np.ones_like(dt),dt,dt**2))
        P=p[window]
        weights=np.ones_like(dt)
        for _ in range(4):
            coeff=np.linalg.lstsq(weights[:,None]*A,weights[:,None]*P,rcond=None)[0]
            error=np.linalg.norm(P-A@coeff,axis=1)
            scale=max(1.,1.5*np.median(error))
            weights=np.sqrt(np.minimum(1.,scale/np.maximum(error,1.e-8)))
        if guard:
            # Development thresholds for these terminal-area replays only.
            # Reject incompatible depth jumps or unstable vertical motion.
            err=np.linalg.norm(P-A@coeff,axis=1)
            if (np.percentile(err,90)>15. or np.linalg.norm(coeff[1])>110.
                    or abs(coeff[1,2])>12. or np.linalg.norm(2.*coeff[2])>10.):
                continue
        spans[i]=window
        out[i]=coeff[:2]
    return out[:,0],out[:,1],np.isfinite(out[:,0,0]),spans


def synchronized(first,linked,queries,*,guard=False):
    a,primary,_=first
    b,matches,_=linked
    if not matches:
        return fit([],np.empty((0,3)),queries)
    left=dict(primary)
    u,sa=a.rays([left[t]['anchor_px'] for t,_ in matches])
    v,sb=b.rays([r['anchor_px'] for _,r in matches])
    result=intersect(a.eye,u,b.eye,v)
    if not np.all(result.valid&sa&sb):
        raise ValueError('expected valid simultaneous pairs')
    return fit([t for t,_ in matches],result.midpoint,queries,guard=guard)
