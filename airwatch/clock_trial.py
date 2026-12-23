"""Development experiment with paired clocks and constant shifts on KDAB circuits."""
from itertools import product
import math

import numpy as np

from flight import sample
from .bearing_rate import fit,plane
from .clock_profile import profile
from .geometry import unit
from .phase_inputs import EYE,FPS,basis,geometry,onset
from .reserve_protocol import identifier

DURATIONS = (6,14,30)
SIGMAS = (.5,3.,6.)
BOUNDS = (0.,.25)
CASES = ('quiet','clock','large_clock','up10','east25','north25','along10','mixed','radial150','drift2')
HZ = 5
SPAN = 2.
TIMES = np.arange(-max(DURATIONS)*HZ//2,max(DURATIONS)*HZ//2+1)/HZ


def settings():
    return product(SIGMAS,CASES,DURATIONS,BOUNDS)


def optical(times,history):
    """Build rays and derivatives for all candidate settings before accessing reports."""
    rates = [fit(history,float(t),SPAN) for t in times]
    if any(r['status']!='estimated' for r in rates):
        raise ValueError('expected uninterrupted analytical optical samples')
    if len({r['track'] for r in rates})!=1 or any(r['eye_enu']!=rates[0]['eye_enu'] for r in rates):
        raise ValueError('requires a single fixed view and target')
    rays = np.array([r['ray_enu'] for r in rates])
    return rays,np.stack([plane(u).T@r['rate_rad_s'] for u,r in zip(rays,rates)])


def measurements(track,station,key):
    """Use separate random streams and one common optical record across all shifts."""
    def stream(sensor):
        return np.random.default_rng(int(identifier(['clock845',sensor,key])[:16],16))

    n = int((max(DURATIONS)+SPAN)*FPS/2)
    times = np.arange(-n,n+1)/FPS
    ray,right,up = basis(sample(track,station+times)[:,:3])
    rng = stream('angle')
    jitter = np.radians(rng.normal(0.,.02,(len(times),2))+rng.normal(0.,.015,2))
    obs = unit(ray+right*jitter[:,0,None]+up*jitter[:,1,None])
    history = [(t,dict(track=1,eye_enu=EYE,ray_enu=u)) for t,u in zip(times,obs)]
    rays,rates = optical(TIMES,history)
    noise = stream('report').normal(size=(len(TIMES),3))
    for i in range(1,len(noise)):
        noise[i] = .9*noise[i-1]+math.sqrt(1.-.9**2)*noise[i]
    return rays,rates,noise


def intervention(track,station,case,sign):
    if case not in CASES or sign not in (-1,1):
        raise ValueError('unknown clock experiment')
    shift = sign*dict(clock=.2,large_clock=.45,mixed=.2).get(case,0.)
    points = sample(track,station+TIMES+shift)[:,:3]-EYE
    delta = np.zeros(3)
    if case in ('east25','north25','up10','mixed'):
        delta[dict(east25=0,north25=1,up10=2,mixed=1)[case]] = sign*(10 if case=='up10' else 25)
    if case=='along10':
        i = len(points)//2
        delta = sign*10.*unit(points[i+1]-points[i-1])
    if case=='radial150':
        return points+sign*150.*unit(points),shift,None
    if case=='drift2':
        return points+sign*2.*TIMES[:,None]*unit(np.cross(points,[0.,0.,1.])),shift,None
    return points+delta,shift,delta


def assess(result,shift,delta):
    """Scorer only. A constant vector has no target on the two changing-offset cases."""
    low,high = result['interval_s']
    valid = result['status']!='inconsistent'
    conditional = result['status']=='conditional'
    has_target = delta is not None
    err = np.subtract(result['enu_m'],delta) if conditional and has_target else None
    return dict(shift_s=shift,status=result['status'],position_score=result['position_score'],
                scatter=result['scatter'],position=valid and result['position_score']>=4.,
                excludes_zero=valid and result['shift_excludes_zero'],
                low_s=low,high_s=high,clock_only_s=result['clock_only_s'],
                best_s=result['profile_s'],error_m=float(np.linalg.norm(err)) if err is not None else None,
                up_error_m=abs(float(err[2])) if err is not None else None)


def measure(fleet,spec):
    sign = (-1)**spec['seed']
    actor = spec['actor']
    track = fleet.tracks[actor]
    station = onset(fleet,actor,spec['phase'],spec['seed'],'development')
    rays,rates,noise = measurements(track,station,spec)
    reports = {case:intervention(track,station,case,sign) for case in CASES}
    rows = []
    for sigma,case,duration,bound in settings():
        points,shift,delta = reports[case]
        selected = abs(TIMES)<=duration/2
        estimate = profile(TIMES[selected],rays[selected],rates[selected],
                           points[selected]+sigma*noise[selected],bound=bound,sigma=sigma)
        rows.append(dict(case=case,duration=duration,sigma=sigma,bound=bound,
                         **assess(estimate,shift,delta)))
    return dict(reference=geometry(track,station),sign=sign,rows=rows)
