"""Compare sustained directional evidence and two measurement times on matched stations."""
from itertools import product

import numpy as np

from . import dose_trial as prior
from .dose_grid import norm,rolling
from .persistent_support import POLICIES
from .phase_inputs import EYE, scenario
from .stress_noise import STRESS, observations
from .sustained_grid import run

DIRECTIONS = ('az0','az45','up','lateral')
GRID = (('control',0),*product(DIRECTIONS,prior.METRES),('radial',150))
INDICES = [prior.GRID.index(a) for a in GRID]
FIELDS = ('first_s','aligned','first_error')
FOLLOW_S = 2.2


def generate(fleet,spec):
    a,p,i,c,h = (spec[k] for k in ('actor','phase','seed','condition','delay_ms'))
    scene = scenario(fleet,a,p,5,i,'matched' if c in STRESS else c,'development')
    noise = scene.noise
    if c in STRESS:
        noise = observations(scene.points,noise,scene.t,fleet.tracks[a],
                             scene.reference['station_s'],c,['station',a,p,i])
    delta = prior.doses(scene,(-1)**i)[INDICES]
    positions = scene.points.copy()
    if h:
        positions[scene.t>=0] = scene.delayed[scene.t>=0]
    return scene,delta,positions+noise+delta-EYE


def base(result):
    """Keep exact baseline first votes and errors from a full Dose866 receipt."""
    return {k:{'early':result['methods'][k]['early'],**{
        field:[result['methods'][k][field][i] for i in INDICES] for field in FIELDS}}
        for k in ('fast','peak')}


def score(scene,delta,obs,active):
    """Downstream only. A late update uses the first packet at least 2.2 s later."""
    t = scene.t
    start = int(np.searchsorted(t,0.))
    if len(t)-start!=45 or not obs['valid'][start:].all():
        raise ValueError('incomplete support')
    b = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    instantaneous = np.einsum('ijk,qik->qij',b,delta)
    target = rolling(instantaneous,obs['start'])
    center = obs['center']
    magnitude = norm(center)
    current = norm(instantaneous)
    actual_error = norm(center-instantaneous)
    error = norm(center-target)
    align = (norm(target)>=.1)&(np.sum(target*center,axis=-1)>0.)
    values = prior.values
    indices = np.arange(len(delta))
    output = {}
    for method in POLICIES:
        flags = active[method]
        early = flags[:,:start].any(axis=1)
        if np.any(early!=early[0]):
            raise ValueError('intervention leaked into history')
        hit = flags[:,start:].any(axis=1)
        first = start+np.argmax(flags[:,start:],axis=1)
        later = np.searchsorted(t,t[first]+FOLLOW_S)
        supported = hit & (later<len(t))
        j = indices,first
        k = indices,np.minimum(later,len(t)-1)
        def initial(x):
            return values(np.where(hit,x[j],-1.))
        def following(x):
            return values(np.where(supported,x[k],-1.))
        output[method] = dict(early=bool(early[0]),first_s=values(np.where(hit,scene.exposure[first],-1.)),
            aligned=(hit&align[j]).tolist(),first_error=initial(error),instant_error=initial(actual_error),
            first_estimate=initial(magnitude),actual=initial(current),
            follow_error=following(actual_error),follow_estimate=following(magnitude),
            follow_s=values(np.where(supported,scene.exposure[k[1]],-1.)),
            still_active=(supported & flags[k]).tolist(),
            peak_supported=(hit & active['peak'][j]).tolist())
    return output


def measure(fleet,spec):
    scene,delta,positions = generate(fleet,spec)
    observed,votes = run(scene.t,scene.observed,positions)
    return score(scene,delta,observed,votes)
