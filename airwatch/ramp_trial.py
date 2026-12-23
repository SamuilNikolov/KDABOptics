"""Measure delay, displacement at detection and signed growth on paired development stations."""
import math

import numpy as np

from .gap_evidence import Packet
from .ramp_inputs import CASES, EYE, generate, intervention
from .ramp_monitor import Monitor, DURATIONS, CLOCKS, METHODS


def observe(stamps, exposures, rays, points):
    """No event time, case name, actor state, or scoring target enters the monitor."""
    detector = Monitor()
    rows = []
    for i,(stamp,when,ray,p) in enumerate(zip(stamps,exposures,rays,points,strict=True)):
        obs = dict(eye_enu=EYE,ray_enu=ray,track=1)
        row = detector.push(Packet(float(stamp),float(when),p,i,obs,1))
        if row is not None:
            rows.append((i,row))
    return rows


def slope_target(t, target):
    centered = t-t[0]
    centered -= centered.mean()
    return (centered@target)/float(centered@centered)


def position_score(sequence, scene, delta, transverse, method):
    """Every link is assumed correct. Keep pre-onset and post-onset hits separate."""
    early = False
    first = None
    n = 0
    for i, observation in sequence:
        x = observation['mean']
        active = x['votes'][method]>=2
        if scene.stamps[i]<0.:
            early |= active
            continue
        n += x['factors'][method] is not None
        if not active or first is not None:
            continue
        g = x['geometry']
        j = i+1-g['samples']
        if g['first_s']!=scene.stamps[j]:
            raise ValueError('changed position support')
        truth = transverse[j:i+1].mean(axis=0)
        first = dict(time_s=round(g['decision_s'],8), change_m=float(np.linalg.norm(delta[i])),
                     transverse_m=float(np.linalg.norm(transverse[i])),
                     mean_error_m=math.hypot(*np.subtract(g['center_m'],truth)),
                     current_error_m=math.hypot(*np.subtract(g['center_m'],transverse[i])))
    return dict(method=method,early=early,measured=n,first=first)


def trend_score(sequence,scene,transverse,duration):
    samples = [(i,r['trends'][duration]) for i,r in sequence if duration in r['trends']]
    i,end = samples[-1]
    fit = end['fit']
    start = i+1-fit['samples']
    if start<0 or scene.stamps[start]<0. or i!=len(scene.stamps)-1:
        raise ValueError('end window lacks ramp support')
    target = slope_target(scene.stamps[start:i+1], transverse[start:i+1])
    rate = fit['rate_mps']
    alarms = []
    for clock in CLOCKS:
        for method in METHODS:
            hits = [float(scene.available[j]) for j,v in samples if v['alerts'][clock,method]]
            alarms.append(dict(clock=clock,method=method,early=any(v<0. for v in hits),
                               first_s=next((round(v,8) for v in hits if v>=0.),None),
                               final=end['alerts'][clock,method]))
    return dict(duration=duration,target=target.tolist(),rate=rate,
                error_mps=math.hypot(*np.subtract(rate,target)),alarms=alarms)


def score(scene,delta,sequence):
    transverse = np.column_stack([np.sum(delta*v,axis=1)
                                  for v in (scene.right,np.cross(scene.right,scene.ray))])
    return dict(positions=[position_score(sequence,scene,delta,transverse,k) for k in METHODS],
                trends=[trend_score(sequence,scene,transverse,d) for d in DURATIONS])


def measure(fleet,spec,cases=CASES):
    scene = generate(fleet,**spec)
    sign = (-1)**spec['seed']
    results = {}
    for c in cases:
        reports,target = intervention(scene,c,sign)
        observed = observe(scene.stamps,scene.available,scene.measurements,reports)
        results[c] = score(scene,target,observed)
    return dict(geometry=scene.reference,sign=sign,results=results)
