"""Extend the 30 s development camera series in both directions to compare longer histories."""
import math

import numpy as np

from flight import sample
from .bearing_rate import fit, plane
from .clock_motion import MODES, compare
from .geometry import unit
from .phase_inputs import EYE,FPS,basis,onset
from .reserve_protocol import identifier

DURATIONS = (30,60,90)
SIGMAS = (.5,3.)
CASES = ('quiet','clock','large_clock','north25','mixed','along10','radial150',
         'drift2','drift_clock','east_drift','east_clock','side25')
CONTROL = dict(clock='quiet',large_clock='quiet',mixed='north25',
               drift_clock='drift2',east_clock='east_drift')
METHODS = MODES+('envelope',)
HZ = 5
TIMES = np.arange(-225,226)/HZ


def draw(track,station,key):
    def rng(sensor):
        return np.random.default_rng(int(identifier(['clock845',sensor,key])[:16],16))
    n = 46*FPS
    camera = np.arange(-n,n+1)/FPS
    rays,h,v = basis(sample(track,station+camera)[:,:3])
    angle = rng('angle')
    core = np.abs(camera)<=16
    jitter = np.empty((len(camera),2))
    jitter[core] = angle.normal(0.,.02,(int(core.sum()),2))
    fixed = angle.normal(0.,.015,2)
    jitter[~core] = angle.normal(0.,.02,(int((~core).sum()),2))
    jitter = np.radians(jitter+fixed)
    obs = unit(rays+h*jitter[:,0,None]+v*jitter[:,1,None])
    history = [(t,dict(track=1,eye_enu=EYE,ray_enu=u)) for t,u in zip(camera,obs,strict=True)]
    # Reuse the exact two-second fits without scanning full histories.
    fitted = [fit(history[j:j+61],float(t),2.) for j,t in zip(range(0,len(camera)-60,6),TIMES,strict=True)]
    if len(fitted)!=len(TIMES) or any(r['status']!='estimated' for r in fitted):
        raise ValueError('incomplete camera series')
    directions = np.array([r['ray_enu'] for r in fitted])
    rates = np.stack([plane(r).T@a['rate_rad_s'] for r,a in zip(directions,fitted,strict=True)])
    report = rng('report')
    noise = np.empty((len(TIMES),3))
    center = np.abs(TIMES)<=15
    for mask in (center,~center):
        noise[mask] = report.normal(size=(int(mask.sum()),3))
    i = int(np.flatnonzero(center)[0])
    for start,stop,step in ((i+1,len(noise),1),(i-1,-1,-1)):
        for j in range(start,stop,step):
            noise[j] = .9*noise[j-step]+math.sqrt(1.-.9**2)*noise[j]
    return directions,rates,noise


def change(track,station,c,sign):
    if c not in CASES or sign not in (-1,1):
        raise ValueError('unknown spatial or timing change')
    dt = sign*(.45 if c=='large_clock' else .2 if c in CONTROL else 0.)
    p = sample(track,station+TIMES+dt)[:,:3]-EYE
    if c in ('mixed','north25'):
        p[:,1] += 25.*sign
    if c=='along10':
        j = len(p)//2
        p += sign*10.*unit(p[j+1]-p[j-1])
    if c=='radial150':
        p += sign*150.*unit(p)
    if c in ('drift2','drift_clock','side25'):
        current = sample(track,station+TIMES)[:,:3]-EYE
        right = unit(np.cross(current,[0.,0.,1.]))
        p += sign*(25. if c=='side25' else 2.*TIMES[:,None])*right
    if c in ('east_drift','east_clock'):
        p[:,0] += sign*2.*TIMES
    return p,dt


def block(fleet,spec):
    actor = spec['actor']
    track = fleet.tracks[actor]
    station = onset(fleet,actor,spec['phase'],spec['seed'],'development')
    r,v,noise = draw(track,station,spec)
    for c in CASES:
        p,dt = change(track,station,c,(-1)**spec['seed'])
        for sigma in SIGMAS:
            for d in DURATIONS:
                u = np.abs(TIMES)<=d/2
                result = compare(TIMES[u],r[u],v[u],p[u]+sigma*noise[u],sigma=sigma)
                for k in METHODS:
                    a = result if k=='envelope' else result['models'][k]
                    accepted = a['status']=='estimated'
                    yield dict(case=c,sigma=sigma,duration=d,method=k,shift_s=dt,
                               valid=accepted,low_s=a['low_s'] if accepted else None,
                               high_s=a['high_s'] if accepted else None,
                               best_s=a.get('best_s') if accepted else None)
