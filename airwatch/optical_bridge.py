"""Causal optical continuation across a possible change of local track keys."""
from collections import deque

import numpy as np


def bridge(t,x,*,handoff=6.5,horizon=2.5,short=False):
    """Give each opening column a partial map to later columns, -1 on gaps.

    Never revive expired histories, initialize from a late report, or pick
    the nearer of two compatible continuations. No audit labels are needed.
    """
    t=np.asarray(t,float)
    x=np.asarray(x,float)
    if (x.ndim!=4 or x.shape[2:]!=(2,3) or t.shape!=(len(x),)
            or not np.isfinite(t).all() or np.any(np.diff(t)<=0.)
            or not np.isfinite(handoff) or not 0.<horizon<=5.):
        raise ValueError('expected ordered stereo position and velocity samples')
    n=x.shape[1]
    history=[deque() for _ in range(n)]
    source=np.full((len(t),n),-1,int)
    for s,now in enumerate(t):
        present=np.isfinite(x[s]).all(axis=(1,2))
        if now<=handoff:
            source[s,present]=np.flatnonzero(present)
        else:
            claim=np.zeros((n,n),bool)
            for k,buf in enumerate(history):
                if not buf:
                    continue
                dt=now-buf[-1][0]
                if dt>horizon+1.e-8:
                    continue
                # A short trailing median reduces sensitivity to the last
                # mixed observation before an abrupt break in the fits.
                if short and dt<=.25:
                    _,a,velocity=buf[-1]
                    p=a+dt*velocity
                else:
                    p=np.median([a+(now-u)*v for u,a,v in buf],axis=0)
                    velocity=np.median([v for u,a,v in buf],axis=0)
                d=np.linalg.norm(x[s,:,0]-p,axis=1)
                dv=np.linalg.norm(x[s,:,1]-velocity,axis=1)
                claim[k]=present&(d<=12.+5.*dt)&(dv<=15.)
            unique=claim&(claim.sum(0)==1)&(claim.sum(1)[:,None]==1)
            ids,cols=np.where(unique)
            source[s,ids]=cols
        for k,j in enumerate(source[s]):
            if j<0:
                continue
            buf=history[k]
            buf.append((now,*x[s,j]))
            while now-buf[0][0]>.5+1.e-8:
                buf.popleft()
    return source


def restore(x,source):
    """Keep holes explicit. Return values indexed by opening columns."""
    if x.shape[:2]!=source.shape or np.any((source< -1)|(source>=x.shape[1])):
        raise ValueError('incompatible continuation map')
    out=np.full_like(x,np.nan)
    t,k=np.where(source>=0)
    out[t,k]=x[t,source[t,k]]
    return out
