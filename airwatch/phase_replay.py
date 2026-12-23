"""Conditional single-track sensitivity on analytical measurements with known correspondence."""
import argparse

import numpy as np

from flight import Fleet
from .displacement import Offset
from .gap_evidence import GapScan,Packet
from .phase_inputs import BEGIN,CASES,CONDITIONS,EYE,PHASES,displacement,scenario
from .prior_scatter import PriorScatter,adjusted


def packets(scene,delta):
    """Pair by exposure under the explicit assumption of a known, stable track."""
    for i,(t,exp,xyz,ray) in enumerate(zip(scene.t,scene.exposure,scene.points+scene.noise+delta,
                                          scene.observed,strict=True)):
        obs = dict(track=1,eye_enu=EYE,ray_enu=ray)
        yield Packet(float(t),float(exp),xyz,i,obs,1)


def detect(stream,hz):
    """Only timestamped measurements and nominal report rate enter the monitors."""
    engine = GapScan(hz,2)
    history = PriorScatter(hz)
    monitor = Offset(report_hz=hz)
    peaks,measurements = [],[]
    persistent = 0
    for p in stream:
        prior = history.push(p)
        if p.stamp<BEGIN:
            continue
        event = engine.push(p)
        if event and event['peak']:
            peaks.append(dict(event,prior=prior,adaptive=adjusted(event,prior)>=5.))
        d = monitor.step(p.stamp,p.observation,p.point,fit=False)
        if 'time_score' in d:
            # Conservative sensitivity arm. Inflate the entire denominator by
            # prior roughness, even the camera contribution. No new links.
            persistent = persistent+1 if d['time_score']>4.*(prior or 1.) else 0
            measurements.append(dict(index=p.frame,decision_s=p.available,alert=d['time_guarded'],
                                     scaled=persistent>=2,
                                     right=d['mean_right_m'],up=d['mean_up_m']))
        else:
            persistent = 0
    return peaks,measurements


def score(scene,delta,peaks,measurements):
    """Labels and intervention time enter only here. Score first decisions, not best errors."""
    idx = int(np.searchsorted(scene.t,0.))
    target = float(scene.t[idx])
    right = scene.right
    up = np.cross(right,scene.ray)
    plane = np.column_stack((np.sum(right*delta,axis=1),np.sum(up*delta,axis=1)))
    out = dict(expected_m=float(np.linalg.norm(delta[idx])),
               transverse_m=float(np.linalg.norm(plane[idx])),
               early_step=any(e['time_guarded'] and e['decision_s']<0 for e in peaks),
               early_adaptive=any(e['adaptive'] and e['decision_s']<0 for e in peaks))
    for name,field in [('step','time_guarded'),('adaptive','adaptive')]:
        e = next((e for e in peaks if e['decision_s']>=0 and e[field]),None)
        aligned = e is not None and e['onset_s']==target
        out[name+'_s'] = None if e is None else e['decision_s']
        out[name+'_aligned'] = aligned
        out[name+'_support'] = bool(aligned and e['transverse_supported'])
        out[name+'_error_m'] = float(np.linalg.norm(delta[idx]-e['enu_m'])) if aligned else None
        out[name+'_vertical_m'] = abs(float(delta[idx,2]-e['enu_m'][2])) if aligned else None
        out[name+'_scale'] = e['prior'] if aligned else None
    # Keep an alarm already present at onset distinct from a new threshold crossing.
    for name,field in [('optical','alert'),('scaled','scaled')]:
        active = False
        out['early_'+name] = any(m[field] and m['decision_s']<0 for m in measurements)
        out[name+'_s'] = None
        for m in measurements:
            if m[field] and not active and m['decision_s']>=0:
                out[name+'_s'] = m['decision_s']
                break
            active = m[field]
    errors = []
    for m in measurements:
        if m['decision_s']>=5.:
            errors.append(float(np.linalg.norm([m['right'],m['up']]-plane[m['index']])))
    out['late_plane_error_m'] = float(np.median(errors)) if errors else None
    return out


def block(scene,hz,sign,cases=CASES):
    for case in cases:
        delta = displacement(scene,case,sign)
        peaks,observed = detect(packets(scene,delta),hz)
        yield dict(case=case,**score(scene,delta,peaks,observed))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('actor')
    p.add_argument('phase',choices=PHASES)
    p.add_argument('--hz',type=int,choices=(1,2,5,10),default=5)
    p.add_argument('--condition',choices=CONDITIONS,default='matched')
    p.add_argument('--seed',type=int,default=0)
    args = p.parse_args()
    scene = scenario(Fleet(),args.actor,args.phase,args.hz,args.seed,args.condition)
    print('Analytical sensitivity, known correspondence')
    print(scene.reference)
    print('case step_s adaptive_s optical_s scaled_s adaptive_error_m late_plane_error_m')
    for r in block(scene,args.hz,(-1)**args.seed):
        print(r['case'],*(None if r[k] is None else round(r[k],3) for k in
                          ('step_s','adaptive_s','optical_s','scaled_s','adaptive_error_m','late_plane_error_m')))
