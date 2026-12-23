"""Replay identical packet losses on controls and displaced reports over frozen camera tracks."""
import argparse
from pathlib import Path

import numpy as np

from flight import Fleet
from .cadence_campaign import ONSET,make_feed,signals
from .gap_evidence import aligned,scan
from .integrity import Feed
from .reserve_protocol import identifier
from .step_replay import verified_clip


CASES = ('noisy','delay','side25','up10','radial150')


def apply_loss(feed,mask):
    """Simulate packets absent on the wire. Preserve invalid fixes when delivered."""
    result = Feed()
    key = 'A'
    for skip,t,point,extra in zip(mask,feed.stamps[key],feed.points[key],feed.extra[key],strict=True):
        if not skip:
            result.stamps[key].append(t)
            result.points[key].append(point)
            result.extra[key].append(extra)
    return result


def score(clip,state,delta,record):
    """Label the first raw and first guarded decision separately, after the causal scan."""
    start = clip['optical'][0]['t']+ONSET
    end = clip['optical'][-1]['t']
    ts = state[1]
    changed = (ts>=start)&(ts<=end)&~state[-1]
    j = int(np.argmax(changed)) if changed.any() else None
    t = float(ts[j]) if j is not None else None
    flags = [e for e in record['found'] if e['decision_s']>=start]
    alarms = [e for e in flags if e['time_guarded']]
    out = dict(opportunities=len(record['opportunities']),delivered=t is not None,
               eligible=t in record['opportunities'],peaks=len(flags),guarded=len(alarms),
               early=len(record['found'])-len(flags),early_guarded=sum(
                   e['time_guarded'] and e['decision_s']<start for e in record['found']),
               peak_aligned=bool(flags and flags[0]['onset_s']==t),
               alert_s=None,bracket_s=None,aligned=False,vector_error_m=None,
               vertical_error_m=None,plane_error_m=None,visual='no_alert',
               correct_link=False,support=False,peak_gap_s=None,
               bracket_start_s=None,bracket_end_s=None,enu_m=None,
               expected_enu_m=None,scale_m=None,scaled_error=None)
    if not alarms:
        return out
    e = alarms[0]
    v = e['visual']
    contains = bool(e['last_before_s']<start<=e['onset_s'])
    if contains!=(e['onset_s']==t):
        raise ValueError('inconsistent temporal bracket or packet mask')
    out.update(alert_s=e['decision_s']-start,bracket_s=e['bracket_s'],aligned=contains,
               bracket_start_s=e['last_before_s']-start,bracket_end_s=e['onset_s']-start,
               enu_m=e['enu_m'],scale_m=e['noise_m']*max(1.,e['scatter']),
               visual=v['status'],support=e['transverse_supported'],peak_gap_s=e['scan_gap_s'])
    if contains:
        diff = np.asarray(e['enu_m'])-delta[j]
        out.update(vector_error_m=float(np.linalg.norm(diff)),vertical_error_m=abs(float(diff[2])))
        out.update(expected_enu_m=delta[j].tolist(),scaled_error=out['vector_error_m']/out['scale_m'])
    if v['status']=='available':
        for frame in e['frames']:
            links = {o['track']:target for o,target in zip(
                clip['optical'][frame]['observations'],clip['targets'][frame],strict=True)}
            if links[e['track']]!=clip['actor']:
                break
        else:
            out['correct_link'] = True
        if contains:
            ray,right = state[4][j],state[5][j]
            projected = np.array([right,np.cross(right,ray)])@delta[j]
            out['plane_error_m'] = float(np.linalg.norm([v['right_m'],v['up_m']]-projected))
    return out


def block(clip,fleet,name,hz,seed,cases=CASES):
    state = signals(fleet,clip,hz,int(identifier([name,seed,hz,'cadence836'])[:12],16))
    for case in cases:
        feed,delta = make_feed(state,case,(-1)**seed)
        stream = aligned(clip['optical'],apply_loss(feed,state[-1]),hz)
        for (order,budget),record in scan(stream,hz).items():
            yield dict(case=case,order=order,budget=budget,**score(clip,state,delta,record))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('name')
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--hz',type=int,choices=(1,2,5,10),default=5)
    args = p.parse_args()
    clip = verified_clip(args.source,args.name)
    print('case order gap_limit eligible peaks guarded aligned optical support latency_s bracket_s error_m')
    for r in block(clip,Fleet(),args.name,args.hz,args.seed):
        print(*(r[k] for k in ('case','order','budget','eligible','peaks','guarded',
                               'aligned','visual','support')),
              *(None if r[k] is None else round(r[k],3) for k in ('alert_s','bracket_s','vector_error_m')))
