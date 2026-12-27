"""Separate an unknown timing step from a simultaneous displacement.

Only the already-triggered prefix enters this fit. Treat weights as diagnostics
until checked against held-out, mixed-fault controls.
"""
import numpy as np

from .age_exposures import camera_rows
from .age_profile import basis,inputs
from .age_sparse import recover

GRID = np.linspace(-.8,.8,33)
CENTRE = len(GRID)//2


def costs(t,k,v,anchor,epoch,rays,knots,grid=GRID):
    """Batch all candidate clock changes using the same angular observations."""
    n = len(t)
    age = np.where(np.arange(n)<k,np.maximum(0.,-grid[:,None]),np.maximum(0.,grid[:,None]))
    # The older state can be on either side. Camera exposure times stay fixed.
    op,_ = basis((t-age).ravel(),knots)
    d = op.shape[1]
    op = op.reshape(len(grid),n,d)/.55
    precision = np.repeat([1./100.,0.,1./4.]+[1./1.2]*len(knots),3)
    fixed = np.diag(precision**2)
    if rays is not None:
        camera = camera_rows(rays,epoch,knots,np.linalg.norm(anchor))
        fixed += camera.T@camera
    gram = np.broadcast_to(fixed,(len(grid),*fixed.shape)).copy()
    transpose = op.swapaxes(1,2)
    gram[:,3:,3:] += np.kron(transpose@op,np.eye(3))
    rhs = np.empty((len(grid),3*(1+d)))
    rhs[:,:3] = anchor/100.**2
    rhs[:,3:] = (transpose@(v/.55)).reshape(len(grid),-1)
    sol = np.linalg.solve(gram,rhs[:,:,None])[:,:,0]
    rss = np.sum((v/.55)**2)+np.sum((anchor/100.)**2)-np.sum(rhs*sol,axis=1)
    sign,logdet = np.linalg.slogdet(gram)
    if np.any(sign<=0.) or not np.isfinite(rss+logdet).all():
        raise ValueError('invalid normal equation')
    return rss-rss[CENTRE],logdet-logdet[CENTRE]


def posterior(cost,point_mass=.5):
    """Discrete sensitivity model with explicit probability at zero step."""
    if not 0.<point_mass<1. or cost.shape!=GRID.shape or not np.isfinite(cost).all():
        raise ValueError('invalid prior or score vector')
    prior = np.full(len(GRID),(1.-point_mass)/(len(GRID)-1))
    prior[CENTRE] = point_mass
    logp = np.log(prior)-.5*cost
    weight = np.exp(logp-logp.max())
    return weight/weight.sum()


def profile(first,update,audit):
    t,k,v,_,anchor,_,_,_ = inputs(first,update,audit)
    rays = recover(audit['views'][:update['n']],v)
    epoch = audit['fixes'][k-1][0]
    knots = np.arange(-10.,12.,2.)
    knots = knots[(knots>t.min()+.5)&(knots<t.max()-.5)]
    result = {}
    for name,angles,breaks in (('motion',None,np.array([])),('camera',rays,np.array([])),
                               ('flexible',rays,knots)):
        rss,volume = costs(t,k,v,anchor,epoch,angles,breaks)
        result[name] = rss+volume
        if name=='flexible':
            result['profile'] = rss
    return result,rays is not None


def estimates(first,update,audit):
    scores,linked = profile(first,update,audit)
    raw,speed = update['estimate_m'],first['speed']
    result = dict(raw=float(raw))
    diagnostics = {}
    for name,cost in scores.items():
        weights = posterior(cost)
        mean = float(weights@GRID)
        sd = float(np.sqrt(weights@(GRID-mean)**2))
        result[name] = float(raw+speed*mean)
        diagnostics[name] = dict(lag_s=mean,lag_sd_s=sd,stationary=float(weights[CENTRE]))
    # Preserve the raw estimate when the profile has little evidence for
    # any timing change. This does not certify the assumed clock.
    flexible = diagnostics['flexible']
    result['guarded'] = result['flexible'] if linked and flexible['stationary']<.2 else float(raw)
    return result,diagnostics,linked
