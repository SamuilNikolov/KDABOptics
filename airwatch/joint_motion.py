"""Separate the effect of position errors from a reported velocity discrepancy.

Reuse the exact 5 Hz development camera tracks, paired noise draws and
velocity-only baseline. This is a factorial sensitivity experiment on
stored observations, not a kinematically integrated flight model.
"""
import numpy as np

from .cadence_campaign import END,ONSET,make_feed,signals
from .rate_capture import capture,verify_tracks
from .rate_trial import HZ,change,decisions,score
from .reserve_protocol import identifier

POSITIONS = ('noisy','north25','east25','up10','radial150','drift2','delay')
VELOCITIES = ('nominal','side2','side5','climb2','speed10','lag200')
WINDOW = 1.
THRESHOLD = 2.


def motion(fleet,actor,t):
    return (fleet.at(t+.04)[actor][:,:3]-fleet.at(t-.04)[actor][:,:3])/.08


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    elapsed,t,_,_,ray,right,*_ = state
    axis = (right,np.cross(right,ray))
    true_v = motion(fleet,clip['actor'],t)
    lagged_v = motion(fleet,clip['actor'],t-.2)
    jitter = np.random.default_rng(key+1).normal(0.,.25,true_v.shape)
    sign = (-1)**seed
    start = clip['optical'][0]['t']
    for position in POSITIONS:
        feed,_ = make_feed(state,position,sign)
        # Association sees only the current position reports. Velocity
        # labels and camera references cannot select the visual output.
        estimates = capture(clip['optical'],feed,HZ)
        results = []
        for case in VELOCITIES:
            delta = change(true_v,lagged_v,ray,right,case,sign)
            delta[elapsed<ONSET] = 0.
            velocity = true_v+delta+jitter
            events = list(decisions(estimates,WINDOW,feed.points['A'],velocity))
            results.append((case,delta,events))
        verified = verify_tracks(clip,estimates)
        for case,delta,events in results:
            # Score the actual transverse velocity difference. Effects
            # from a displaced reported position count as velocity error.
            truth = np.column_stack([np.sum(delta*x,axis=1) for x in axis])
            for row in score(t,start+ONSET,start+END,truth,verified,WINDOW,events):
                if row['threshold_mps']==THRESHOLD:
                    yield dict(position=position,case=case,**row)
