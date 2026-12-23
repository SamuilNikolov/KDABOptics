"""Analytical circuit geometry and independent noisy sightlines for sensitivity tests.

An unobstructed, continuously tracked target is assumed. No image model or
visibility prediction is evaluated here. The origin matches a recorded
synthetic detail camera, not a surveyed optical center.
"""
from dataclasses import dataclass
import math

import numpy as np

from flight import sample
from .geometry import unit
from .reserve_protocol import identifier

EYE = np.array([1416.291171150197,413.6133118903172,17.80937817633152])
PHASES = ('rotation','liftoff','crosswind','downwind','base','final','flare','exit')
CONDITIONS = ('matched','larger_noise','short_memory','rough_bearing','time_jitter')
CASES = ('noisy','delay','side5','side10','side25','up10','north25','east25','radial150','drift2')
# Nominal frames are assumed to arrive at 30 Hz. Use the first exposure
# following a report to retain a realistic, bounded time alignment error.
FPS = 30
BEGIN,END = -8.,9.


@dataclass(frozen=True)
class Scenario:
    t: np.ndarray
    exposure: np.ndarray
    points: np.ndarray
    delayed: np.ndarray
    noise: np.ndarray
    ray: np.ndarray
    right: np.ndarray
    observed: np.ndarray
    reference: dict


def basis(points):
    rays = unit(points-EYE)
    right = unit(np.cross(rays,[0.,0.,1.]))
    if np.any(np.linalg.norm(right,axis=1)<.99):
        raise ValueError('singular viewing direction')
    return rays,right,np.cross(right,rays)


def onset(fleet,actor,phase,seed,split):
    """Draw an interior station, independent of both sensors and report condition."""
    if phase not in PHASES or split not in ('development','prospective'):
        raise ValueError('unknown phase or split')
    info = fleet.info[actor]
    events = info['events']
    a = events[phase]
    b = min([v for v in events.values() if v>a]+[info['period']])
    rng = np.random.default_rng(int(identifier(['station840',split,actor,phase,seed])[:12],16))
    return float(a+(b-a)*rng.uniform(.1,.9))


def geometry(track,t):
    x = sample(track,t)
    vel = (sample(track,t+.1)[:3]-sample(track,t-.1)[:3])/.2
    sight = x[:3]-EYE
    bearing = math.degrees(math.atan2(sight[0],sight[1]))
    # Horizontal aspect. Zero means nose towards the observer and 180 means tail.
    aspect = abs((float(x[3])-bearing)%360.-180.)
    return dict(station_s=t,range_m=float(np.linalg.norm(sight)),height_above_eye_m=float(sight[2]),
                speed_mps=float(np.linalg.norm(vel[:2])),climb_mps=float(vel[2]),aspect_deg=float(aspect),
                heading_deg=float(x[3]),pitch_deg=float(x[4]),bank_deg=float(x[5]))


def scenario(fleet,actor,phase,hz,seed,condition,split='development'):
    if condition not in CONDITIONS or hz not in (1,2,5,10):
        raise ValueError('unknown sensor setting')
    station = onset(fleet,actor,phase,seed,split)
    track = fleet.tracks[actor]
    rng = np.random.default_rng(int(identifier(['measure840',split,actor,phase,hz,seed])[:12],16))
    # At least 30 earlier reports are available to the noise calibration.
    ticks = np.arange(-max(40,round(16*hz)),int(END*hz))
    t = (ticks+.22+rng.uniform(-.065,.065,len(ticks)))/hz
    exposure = np.ceil(t*FPS)/FPS
    exact = sample(track,station+t)[:,:3]
    delayed = sample(track,station+t-.2)[:,:3]
    ray,right,_ = basis(exact)
    optical,h,v = basis(sample(track,station+exposure)[:,:3])
    bearing_sigma = .06 if condition=='rough_bearing' else .02
    noise_angles = np.radians(rng.normal(0.,bearing_sigma,(len(t),2))+rng.normal(0.,.015,2))
    observed = unit(optical+h*noise_angles[:,0,None]+v*noise_angles[:,1,None])
    rho = .4 if condition=='short_memory' else .9
    sigma = 6. if condition=='larger_noise' else 3.
    noise = rng.normal(0.,sigma,exact.shape)
    for i,dt in enumerate(np.diff(t),1):
        corr = rho**(dt/.2)
        noise[i] = corr*noise[i-1]+math.sqrt(1.-corr*corr)*noise[i]
    if condition=='time_jitter':
        offsets = np.clip(rng.normal(0.,.04,len(t)),-.12,.12)
        noise += sample(track,station+t+offsets)[:,:3]-exact
    return Scenario(t,exposure,exact,delayed,noise,ray,right,observed,geometry(track,station))


def displacement(scene,case,sign):
    if sign not in (-1,1) or case not in CASES:
        raise ValueError('unknown intervention')
    delta = np.zeros_like(scene.points)
    if case=='delay':
        delta = scene.delayed-scene.points
    elif case=='drift2':
        delta = scene.right*(2.*sign*scene.t[:,None])
    elif case.startswith('side'):
        delta = scene.right*int(case[4:])*sign
    elif case=='radial150':
        delta = scene.ray*150.*sign
    elif case in ('east25','north25','up10'):
        delta[:,('east25','north25','up10').index(case)] = sign*(10 if case=='up10' else 25)
    delta[scene.t<0.] = 0.
    return delta
