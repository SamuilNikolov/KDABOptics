"""Factorial test of position direction versus independently signed velocity changes."""
from itertools import product

import numpy as np

from .cadence_campaign import END,ONSET,make_feed,signals
from .joint_motion import HZ,POSITIONS,THRESHOLD,WINDOW,change,motion
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier
from .scale_velocity import POINTS,SCALES,Votes

VELOCITIES = ('nominal','side2','side5','climb2','speed10')
# Delay and unchanged controls do not have a spatial sign.
DIRECTIONS = tuple((p,orientation) for p in POSITIONS for orientation in
                   (('base',) if p in ('noisy','delay') else ('same','opposite')))


def settings():
    for (p,o),c,k in product(DIRECTIONS,VELOCITIES,SCALES):
        yield p,o,c,k


def observe(t,estimates,points,velocity):
    votes = Votes(HZ)
    series = {k:[] for k in SCALES}
    for i,(stamp,point,v) in enumerate(zip(t,points,velocity,strict=True)):
        fit = estimates[i,WINDOW]
        for k,(x,value) in votes.push(stamp,fit,point,v).items():
            series[k].append((i,fit['available_s'],x,value))
    return series


def score(series,t,start,verified,truth):
    """Use all contributors to each vote. Never retry the first failed attribution."""
    # Match the absolute change timestamp used by Joint849. Subtracting
    # start and ONSET separately rounds some response delays differently.
    change_at = start+ONSET
    post = t>=change_at
    ok = [verified[i,WINDOW]=='verified' for i in range(len(t))]
    for k,events in series.items():
        first = settled = None
        votes = settled_votes = verified_samples = 0
        early = False
        errors = []
        for i,when,x,value in events:
            if when>=start+END:
                continue
            if post[i] and ok[i]:
                verified_samples += 1
                if k in POINTS:
                    errors.append(float(np.linalg.norm(x-truth[i])))
            if value is None:
                continue
            clean = all(ok[i-2:i+1])
            if post[i] and clean:
                votes += 1
                settled_votes += int(post[i-2])
            if value<THRESHOLD:
                continue
            if not post[i]:
                early = True
                continue
            if first is None:
                first = (when-change_at,clean)
            if post[i-2] and settled is None:
                settled = (when-change_at,clean)
        yield dict(scale=k,verified=verified_samples,early=early,votes=votes,settled_votes=settled_votes,
                   first_s=first[0] if first else None,verified_s=first[0] if first and first[1] else None,
                   settled_s=settled[0] if settled and settled[1] else None,
                   error_p50=float(np.percentile(errors,50)) if errors else None)


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    elapsed,t,_,_,ray,right,*_ = state
    base = motion(fleet,clip['actor'],t)
    lagged = motion(fleet,clip['actor'],t-.2)
    jitter = np.random.default_rng(key+1).normal(0.,.25,base.shape)
    sign = (-1)**seed
    shifts = {}
    for case in VELOCITIES:
        delta = change(base,lagged,ray,right,case,sign)
        delta[elapsed<ONSET] = 0.
        shifts[case] = delta
    for pos,orientation in DIRECTIONS:
        feed,_ = make_feed(state,pos,-sign if orientation=='opposite' else sign)
        estimates = capture(clip['optical'],feed,HZ)
        results = {c:observe(t,estimates,feed.points['A'],base+dx+jitter) for c,dx in shifts.items()}
        verified = verify_tracks(clip,estimates)
        for case,series in results.items():
            truth = np.column_stack([np.sum(shifts[case]*x,axis=1) for x in (right,np.cross(right,ray))])
            for row in score(series,t,clip['optical'][0]['t'],verified,truth):
                yield dict(position=pos,orientation=orientation,case=case,**row)
