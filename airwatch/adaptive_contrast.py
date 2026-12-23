"""A covariance screen for candidate optical changes. No aircraft type or reference input."""
import numpy as np

from .block_contrast import N,POST,LIMITED,WIDE,decide,project,variance
from .dose_grid import norm

# Short history evidence, long history evidence, required normalized displacement.
# The tolerance is in minus twice the restricted log likelihood, relative to the best fit.
VARIANTS = dict(best14=(0.,None,4.75),plausible14=(4.61,None,4.75),
                cautious14=(9.22,None,4.75),plausible30=(None,4.61,4.75),
                dual30=(4.61,4.61,4.75),strict30=(9.22,9.22,5.25))
METHODS = ('robust45','robust5',*VARIANTS,'dual5','strict5')
LONG = 30


def relative_deviance(t,points):
    """Profile an independent quadratic and step per ENU component.

    Rows are candidate histories ending at the contrast maximum. Each row
    has a separate actual time grid. Suppress the last six-sample shift
    when assessing scatter, using the same design for every covariance.
    """
    t,p = np.asarray(t,float),np.asarray(points,float)
    if (t.ndim!=2 or t.shape[1] not in (N,LONG) or p.shape!=(*t.shape,3)
            or not np.isfinite(t).all() or not np.isfinite(p).all()
            or np.any(np.diff(t,axis=1)<=0)):
        raise ValueError('expected increasing times and finite ENU measurements')
    u = (t-t[:,[-POST]])/(t[:,[-1]]-t[:,[0]])
    x = np.stack([np.ones_like(u),u,u*u,u>=0],axis=2)
    y = p-p[:,[0]]
    dt = np.diff(t,axis=1)/.2
    scores = []
    for sigma,rho in WIDE:
        phi = rho**dt
        sd = np.ones_like(t)*sigma
        sd[:,1:] *= np.sqrt(1.-phi**2)
        def whiten(v):
            z = v.copy()
            z[:,1:] -= phi[...,None]*v[:,:-1]
            return z/sd[...,None]
        a,b = whiten(x),whiten(y)
        tr = a.swapaxes(1,2)
        gram = tr@a
        residual = b-a@np.linalg.solve(gram,tr@b)
        sign,logdet = np.linalg.slogdet(gram)
        if np.any(sign<=0):
            raise ValueError('singular motion design')
        scores.append(np.sum(residual**2,axis=(1,2))+3.*(2.*np.log(sd).sum(axis=1)+logdet))
    matrix = np.stack(scores,axis=-1)
    return matrix-matrix.min(axis=1,keepdims=True)


def screen(t,points,limited_m,nearest_m):
    """Reconsider a limited-scale peak. A long fit cannot overrule a required short fit."""
    short = t[:,-N:]
    d14 = relative_deviance(short,points[:,-N:])
    d30 = relative_deviance(t,points) if t.shape[1]==LONG else None
    dt = abs(short[:,:,None]-short[:,None,:])/.2
    variances = np.stack([variance(dt,[c]) for c in WIDE],axis=-1)
    minimum = variances[:,:len(LIMITED)].max(axis=1)
    optical = np.maximum(0.,limited_m**2-minimum)
    result = {}
    for k,(s,l,limit) in VARIANTS.items():
        if l is not None and d30 is None:
            continue
        plausible = np.zeros_like(d14,bool)
        if s is not None:
            plausible |= d14<=s
        if l is not None:
            plausible |= d30<=l
        maximum = np.max(np.where(plausible,variances,0.),axis=1)
        scale = np.sqrt(np.maximum(maximum,minimum)+optical)
        result[k] = dict(scale=scale,accepted=nearest_m>=scale*limit)
    return result


def predict(t,rays,points):
    """Add screened Timed peaks to one of two fixed baselines."""
    t,p = np.asarray(t,float),np.asarray(points,float)
    obs,ready,base = decide(t,rays,p)
    robust = base['robust45']
    votes = {k:robust.copy() for k in METHODS}
    for k in ('robust5','dual5','strict5'):
        votes[k] = base['robust5'].copy()
    i,j = np.nonzero(base['timed']&~base['robust5'])
    for n,mask in ((N,j<LONG),(LONG,j>=LONG)):
        if not mask.any():
            continue
        q,r = i[mask],j[mask]
        # The contrast maximum ends on r-1. Report r only confirms it.
        indices = r[:,None]+np.arange(-n,0)
        key = q,r-N
        nearest = norm(project(obs['delta'][key],obs['velocity'][key],.25))
        result = screen(t[indices],p[q[:,None],indices],obs['scale']['limited'][key],nearest)
        for k,out in result.items():
            votes[k][q,r] |= out['accepted']
            if k in ('dual30','strict30'):
                votes[{'dual30':'dual5','strict30':'strict5'}[k]][q,r] |= out['accepted']
    return obs,ready,votes
