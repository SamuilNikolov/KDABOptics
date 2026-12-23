"""Produce analytical camera and position measurements on a known kinematic path.

The caller supplies disjoint geometry and sensor random streams. Nothing
here selects a detector, invokes tracking, or scores the comparison.
"""
from dataclasses import dataclass

import numpy as np

from .analytic_pass import Pass
from .geometry import unit
from .phase_inputs import EYE,FPS,Scenario,basis

DISTANCE = dict(near=(900.,1400.),medium=(1800.,2700.),far=(3200.,5200.))
ASPECT = dict(approach=(0.,35.),crossing=(60.,120.),recede=(145.,180.))
SPEED = dict(slow=(26.,43.),fast=(60.,82.))
MAX_DRAWS = 128


def draw(rng,distance,aspect,speed):
    """Sample geometry before generating any sensor terms. Return rejection count."""
    for skipped in range(MAX_DRAWS):
        bearing = rng.uniform(0.,360.)
        angle = rng.uniform(*ASPECT[aspect])*rng.choice([-1.,1.])
        path = Pass(bearing,rng.uniform(*DISTANCE[distance]),rng.uniform(80.,480.),
                    (bearing+180.+angle)%360.,rng.uniform(*SPEED[speed]),
                    rng.uniform(-.45,.45),rng.uniform(-4.,4.),rng.uniform(-.12,.12),
                    rng.uniform(1.,4.),rng.uniform(16.,32.),rng.uniform(0.,360.))
        horizontal,vertical = path.clearance()
        if horizontal>=300. and vertical>=30.:
            return path,skipped
    raise ValueError('geometry budget exhausted before a valid draw')


@dataclass(frozen=True)
class Noise:
    position_m: float = 3.
    position_rho: float = .9
    sight_deg: float = .02
    sight_rho: float = 0.
    alignment_deg: float = .015
    clock_s: float = 0.

    def __post_init__(self):
        if (not all(np.isfinite(x) and x>=0. for x in vars(self).values())
                or max(self.position_rho,self.sight_rho)>=1. or self.clock_s>.12):
            raise ValueError('invalid sensor parameters')


PROFILES = dict(nominal=Noise(),larger=Noise(6.),quick=Noise(3.,.4),slow=Noise(6.,.975),
                optics=Noise(sight_deg=.06),persistent_optics=Noise(sight_deg=.06,sight_rho=.95),
                jitter=Noise(clock_s=.04),combined=Noise(6.,.975,.06,.95,.03,.04))


@dataclass(frozen=True)
class Innovations:
    t: np.ndarray
    position: np.ndarray
    bearing: np.ndarray
    fixed: np.ndarray
    jitter: np.ndarray


def innovations(rng,t=None):
    """One shared set per station. No reselection by profile or scenario."""
    if t is None:
        t = (np.arange(-80,45)+.22+rng.uniform(-.065,.065,125))/5.
    t = np.array(t,float,copy=True)
    if (t.shape!=(125,) or not np.isfinite(t).all() or np.any(np.abs(np.diff(t)-.2)>.04)
            or np.searchsorted(t,0.)!=80 or t[0]< -16.1 or t[-1]>=9.):
        raise ValueError('expected a contiguous 5 Hz station')
    return Innovations(t,rng.normal(size=(len(t),3)),rng.normal(size=(len(t),2)),
                       rng.normal(size=2),rng.normal(size=len(t)))


def correlated(t,white,rho):
    """Use actual measurement separations and a stationary first draw."""
    a = rho**(np.diff(t)/.2)
    x = white.copy()
    x[1:] *= np.sqrt(1.-a**2)[:,None]
    for j,v in enumerate(a,1):
        x[j] += v*x[j-1]
    return x


def measure(position,reference,draws,noise):
    """Position(time vector) returns absolute ENU. Keep ideal and observed rays separate."""
    t = draws.t
    exposure = np.ceil(t*FPS)/FPS
    offsets = np.clip(draws.jitter*noise.clock_s,-.12,.12)
    points = position(t)
    ray,right,_ = basis(points)
    optical,h,v = basis(position(exposure))
    angles = np.radians(correlated(exposure,draws.bearing,noise.sight_rho)*noise.sight_deg
                        +draws.fixed*noise.alignment_deg)
    observed = unit(optical+h*angles[:,0,None]+v*angles[:,1,None])
    errors = correlated(t,draws.position,noise.position_rho)*noise.position_m
    # Evaluate jitter *at* the shifted time too, so curvature and acceleration
    # are retained in the simultaneous delay condition.
    jittered = position(t+offsets)
    delayed = points+(position(t-.2+offsets)-jittered)
    shift = errors+(jittered-points)
    return Scenario(t,exposure,points,delayed,shift,ray,right,observed,reference)


def on_pass(path,draws,noise):
    return measure(lambda t:path.state(t)[0]+EYE,path.station(),draws,noise)
