"""Batch prolonged direction votes, keeping the original signed measurement and region."""
import numpy as np

from .dose_grid import compare, norm
from .memory_scale import extend
from .persistent_support import POLICIES


def run(t,rays,points):
    """Contiguous 5 Hz camera samples. One series per row, without reference inputs."""
    obs = compare(t,rays,points)
    extend(t,points,obs)
    v = obs['velocity']
    z = obs['center']
    vv = np.sum(v*v,axis=-1)
    dt = np.sum(z*v,axis=-1)/np.where(vv>0.,vv,1.)
    nearest = z-v*np.clip(dt,-.25,.25)[...,None]
    d = norm(nearest)
    direction = nearest/np.where(d>0.,d,1.)[...,None]
    rules = obs['rules']
    votes = {k:(obs['nearest']>a['radius']) & obs['valid'] for k,a in rules.items()}
    sustained = {k:rules[k]['active'] for k in ('fast','peak')}
    # For each endpoint compare every prior vote to the endpoint direction,
    # not just to its immediate neighbor. Windows include the ending vote.
    aligned = votes['nominal'].copy()
    counts = {k:np.cumsum(a,axis=1) for k,a in votes.items()}
    for n in range(2,max(x[1] for x in POLICIES.values())+1):
        j = n-1
        aligned[:,:j] = False
        if j>=len(t):
            continue
        dot = np.sum(direction[:,j:]*direction[:,:-j],axis=-1)
        aligned[:,j:] &= (dot>=.75) & votes['nominal'][:,:-j]
        for name,(k,size,needed) in POLICIES.items():
            if size!=n or n==2:
                continue
            count = counts[k].copy()
            count[:,n:] -= counts[k][:,:-n]
            sustained[name] = sustained['peak'] | (aligned & votes[k] & (count>=needed))
    for name in POLICIES:
        if name not in sustained:
            sustained[name] = sustained['peak'].copy()
    return obs,sustained
