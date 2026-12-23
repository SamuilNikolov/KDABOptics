"""Development-only long single-target tracks with paired optical and position errors."""
from dataclasses import dataclass

import numpy as np

from flight import sample
from .geometry import unit
from .phase_inputs import EYE, FPS, basis, geometry, onset
from .reserve_protocol import identifier

HZ = 5
BEFORE = 36
AFTER = 60
CONDITIONS = ('matched','larger_noise','switch','rough_bearing','combined')
RATES = dict(noisy=0., delay=0., side025=.25, side05=.5, side1=1., side2=2.,
             rise05=.5, rise1=1., east1=1., north1=1., radial25=2.5, side1_delay=1.)
CASES = tuple(RATES)


@dataclass(frozen=True)
class Scene:
    stamps: np.ndarray
    available: np.ndarray
    measurements: np.ndarray
    points: np.ndarray
    delayed: np.ndarray
    noise: np.ndarray
    ray: np.ndarray
    right: np.ndarray
    reference: dict


def generate(fleet, actor, phase, seed, condition):
    if condition not in CONDITIONS:
        raise ValueError('unknown observation setting')
    station = onset(fleet,actor,phase,seed,'development')
    track = fleet.tracks[actor]
    rng = np.random.default_rng(int(identifier(['ramp860',actor,phase,seed])[:16],16))
    ticks = np.arange(-BEFORE*HZ, AFTER*HZ)
    n = len(ticks)
    stamps = (ticks+.22+rng.uniform(-.065,.065,n))/HZ
    available = np.ceil(stamps*FPS)/FPS
    exact = sample(track,station+stamps)[:,:3]
    delayed = sample(track,station+stamps-.20)[:,:3]
    ray,right,_ = basis(exact)
    optical,h,v = basis(sample(track,station+available)[:,:3])
    angle = .06 if condition in ('combined','rough_bearing') else .02
    noise = np.radians(rng.normal(0.,angle,(n,2))+rng.normal(0.,.015,2))
    measurements = unit(optical+h*noise[:,0,None]+v*noise[:,1,None])
    error = rng.normal(size=exact.shape)
    corr = .9**(np.diff(stamps)/.2)
    error[1:] *= np.sqrt(1.-corr**2)[:,None]
    for i,a in enumerate(corr,1):
        error[i] += a*error[i-1]
    # The switch schedule is paired across interventions, independent of onset.
    switch = ((stamps+rng.uniform(0.,60.))%60.)>=30.
    if condition in ('switch','combined'):
        error *= np.where(switch,6.,3.)[:,None]
    else:
        error *= 6. if condition=='larger_noise' else 3.
    if condition=='combined':
        jitter = np.clip(rng.normal(0.,.04,n),-.12,.12)
        error += sample(track,station+stamps+jitter)[:,:3]-exact
    return Scene(stamps,available,measurements,exact,delayed,error,ray,right,geometry(track,station))


def intervention(scene,case,sign):
    """Return a simulated report and separate, spatial-only ENU scoring target."""
    if sign not in (-1,1) or case not in CASES:
        raise ValueError('unknown shift')
    delta = np.zeros_like(scene.points)
    growth = sign*RATES[case]*np.maximum(0.,scene.stamps)
    if case.startswith('side'):
        delta = scene.right*growth[:,None]
    elif case=='radial25':
        delta = scene.ray*growth[:,None]
    elif case not in ('noisy','delay'):
        axis = 0 if case=='east1' else 1 if case=='north1' else 2
        delta[:,axis] = growth
    base = scene.points.copy()
    if case in ('delay','side1_delay'):
        use = scene.stamps>=0.
        base[use] = scene.delayed[use]
    return base+scene.noise+delta, delta
