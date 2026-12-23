"""Local demonstration input from verified synthetic camera observations and simulated velocity."""
import argparse
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .cadence_campaign import ONSET,signals
from .delivery_campaign import decoded,inputs
from .delivery_replay import PROFILES,arrivals
from .joint_motion import POSITIONS
from .rate_trial import CASES,HZ,change
from .reserve_protocol import identifier
from .step_replay import verified_clip


def events(source,name,case,seed,profile,position='noisy',reverse=False):
    if position not in POSITIONS or reverse and position in ('noisy','delay'):
        raise ValueError('choose a signed position change to reverse its direction')
    clip = verified_clip(source,name)
    frames,_ = inputs(clip)
    fleet = Fleet()
    rng = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,rng)
    reports = decoded(state,position,seed+int(reverse))
    elapsed,t,_,_,ray,right,*_ = state
    def motion(s):
        return (fleet.at(s+.04)[clip['actor']][:,:3]-fleet.at(s-.04)[clip['actor']][:,:3])/.08
    v = motion(t)
    shift = change(v,motion(t-.2),ray,right,case,(-1)**seed)
    shift[elapsed<ONSET] = 0.
    v += shift+np.random.default_rng(rng+1).normal(0.,.25,v.shape)
    for report,velocity in zip(reports,v,strict=True):
        report['velocity_enu_mps'] = velocity.tolist()
    return arrivals(frames,reports,profile,seed)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--clip',default='WX_ReserveSquall_landing_A320neo')
    p.add_argument('--case',choices=CASES,default='side5')
    p.add_argument('--position',choices=POSITIONS,default='noisy')
    p.add_argument('--reverse-position',action='store_true')
    p.add_argument('--seed',type=int,choices=range(12),default=0)
    p.add_argument('--profile',choices=PROFILES,default='prompt')
    args = p.parse_args()
    data = events(args.source,args.clip,args.case,args.seed,args.profile,args.position,args.reverse_position)
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        for event in data:
            print(json.dumps(event,allow_nan=False,separators=(',',':')),file=f)
