"""Create arrays for the position comparison. Retain spatial truth only for scoring."""
from dataclasses import dataclass
import math

import numpy as np

from .phase_inputs import EYE

SIZES = (5,10,15,25,50,100)
AXES = ('lateral','vertical','east','north','oblique','forward')
EXTRA = (('radial',150),('sloped',25),('ramp',1),('ramp',2))
CASES = (('control',0),*((k,d) for k in AXES for d in SIZES),*EXTRA)


@dataclass(frozen=True)
class Observations:
    # The comparator receives only these three arrays.
    stamps: np.ndarray
    rays: np.ndarray
    reports: np.ndarray


def spatial(scene,sign):
    """Metric ENU perturbations before applying the shared noisy position process."""
    if sign not in (-1,1):
        raise ValueError('invalid direction sign')
    j = int(np.searchsorted(scene.t,0.))
    horizontal = scene.ray[j].copy()
    horizontal[2] = 0.
    length = np.linalg.norm(horizontal)
    if length<1.e-6:
        raise ValueError('undefined azimuth')
    horizontal /= length
    side = scene.right[j]
    east,north,up = np.eye(3)
    directions = dict(lateral=scene.right,vertical=up,east=east,north=north,
                      oblique=(horizontal+side)/math.sqrt(2.),forward=horizontal,
                      radial=scene.ray,sloped=.8*side+.6*up,ramp=scene.t[:,None]*scene.right)
    out = np.zeros((len(CASES),len(scene.t),3))
    for i,(kind,magnitude) in enumerate(CASES[1:],1):
        out[i] = sign*magnitude*directions[kind]
    out[:,:j] = 0.
    return out


def inputs(scene,delta,delay_ms):
    """Shared report measurement draw, including on each zero-spatial-shift control."""
    if delay_ms not in (0,200) or np.shape(delta)!=(len(CASES),len(scene.t),3):
        raise ValueError('unexpected delay or scenario array')
    measured = scene.points.copy()
    if delay_ms:
        active = scene.t>=0.
        measured[active] = scene.delayed[active]
    return Observations(scene.t,scene.observed,measured+scene.noise+delta-EYE)
