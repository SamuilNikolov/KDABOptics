"""Direction, motion and report-size sensitivity on analytical camera bearings."""
import numpy as np

from .dose_grid import METHODS,compare,distance,norm,rolling
from .phase_inputs import EYE,scenario

ANGLES = (0,15,-15,30,-30,45,-45,60,-60,75,-75,90)
DIRECTIONS = tuple('az'+str(d) for d in ANGLES)+('up','lateral','radial')
METRES = (3,5,8,10,12,15,20,25,35,50,75,100,150)
GRID = (('control',0),)+tuple((direction,d) for direction in DIRECTIONS for d in METRES)
CONDITIONS = ('matched','larger_noise','short_memory','rough_bearing','time_jitter')
DELAYS = (0,200)


def doses(scene,sign):
    """The horizontal perturbations are fixed in ENU after the first altered report."""
    if sign not in (-1,1):
        raise ValueError('expected a signed intervention')
    i = int(np.searchsorted(scene.t,0.))
    u = scene.ray[i].copy()
    u[2] = 0.
    u /= norm(u)
    right = scene.right[i]
    angles = np.radians(ANGLES)[:,None]
    az = np.cos(angles)*u+np.sin(angles)*right
    shift = np.empty((len(DIRECTIONS),len(scene.t),3))
    shift[:len(az)] = az[:,None,:]
    shift[-3] = [0.,0.,1.]
    shift[-2] = scene.right
    shift[-1] = scene.ray
    shift[:,:i] = 0.
    values = np.empty((len(GRID),len(scene.t),3))
    values[0] = 0.
    values[1:] = (sign*shift[:,None,:,:]*np.array(METRES)[None,:,None,None]).reshape(-1,len(scene.t),3)
    return values


def observations(scene,deltas,delay_ms):
    if delay_ms not in DELAYS:
        raise ValueError('unsupported delay')
    base = scene.points.copy()
    if delay_ms:
        base[scene.t>=0] = scene.delayed[scene.t>=0]
    return compare(scene.t,scene.observed,base+scene.noise+deltas-EYE)


def values(x):
    return np.round(x,6).tolist()


def score(scene,delta,observed):
    """Reference projections arrive after all measurements and votes are complete."""
    t = scene.t
    post = t>=0
    late = t>=5.
    if post.sum()!=45 or late.sum()!=20 or not observed['valid'][post].all():
        raise ValueError('expected full 5 Hz support for nine seconds after change')
    basis = np.stack((scene.right,np.cross(scene.right,scene.ray)),axis=1)
    actual = np.einsum('ijk,qik->qij',basis,delta)
    target = rolling(actual,observed['start'])
    error = observed['center']-target
    expected = norm(target)
    needed = distance(error,observed['velocity'])
    mean_error = norm(error)
    n = len(delta)
    trials = np.arange(n)
    results = dict(late_truth=values(np.median(expected[:,late],axis=1)),
                   late_error=values(np.median(mean_error[:,late],axis=1)),methods={})
    for method in METHODS:
        arm = observed['rules'][method]
        radius = arm['radius']
        active = arm['active']
        early = active[:,~post].any(axis=1)
        if not np.all(early==early[0]):
            raise ValueError('future leakage')
        alerts = active[:,post]
        hit = alerts.any(axis=1)
        first = np.argmax(alerts,axis=1)+np.searchsorted(t,0.)
        stamps = scene.exposure[first]
        ok = (needed[:,post]<=radius[:,post]+1.e-7).all(axis=1)
        lower = np.maximum(0.,observed['nearest']-radius)
        # Direction is meaningful only for nonzero targets. At the alert it
        # refers to the signed rolling mean in the instantaneous image axes.
        j = (trials,first)
        dot = (target[j]*observed['center'][j]).sum(axis=1)
        same = hit & (expected[j]>=.1) & (dot>0.)
        payload = dict(early=bool(early[0]),first_s=values(np.where(hit,stamps,-1.)),
                       aligned=same.tolist(),covered=ok.tolist(),
                       first_error=values(np.where(hit,mean_error[j],-1.)),
                       late_lower=values(np.median(lower[:,late],axis=1)))
        results['methods'][method] = payload
    return results


def measure(fleet,spec):
    scene = scenario(fleet,spec['actor'],spec['phase'],5,spec['seed'],spec['condition'],'development')
    delta = doses(scene,(-1)**spec['seed'])
    estimates = observations(scene,delta,spec['delay_ms'])
    return dict(geometry=scene.reference,**score(scene,delta,estimates))
