"""Velocity discrepancies on a fixed-lag camera history without inferring radial velocity."""
from collections import Counter,deque

import numpy as np

from .bearing_rate import WINDOWS,compare
from .cadence_campaign import END,ONSET,make_feed,signals
from .geometry import unit
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier

CASES = ('nominal','side1','side2','side5','climb2','climb5','speed10','course5','radial10',
         'east3','north3','lag200')
SCALES = ('reported','span')
THRESHOLDS = (1.,2.,4.)
HZ = 5


def change(velocity,earlier,ray,right,case,sign):
    """Change one reported quantity. Positive course rotates clockwise from north."""
    if case not in CASES or sign not in (-1,1):
        raise ValueError('unexpected velocity change')
    shift = np.zeros_like(velocity)
    if case.startswith('side'):
        shift = sign*int(case[4:])*right
    elif case.startswith('climb'):
        shift[:,2] = sign*int(case[5:])
    elif case=='speed10':
        shift[:,:2] = 10.*sign*unit(velocity[:,:2])
    elif case=='course5':
        angle = np.radians(sign*5.)
        c,s = np.cos(angle),np.sin(angle)
        shift[:,:2] = velocity[:,:2]@np.array([[c,-s],[s,c]])-velocity[:,:2]
    elif case=='radial10':
        shift = sign*10.*ray
    elif case in ('east3','north3'):
        shift[:,int(case=='north3')] = sign*3.
    elif case=='lag200':
        shift = earlier-velocity
    return shift


def decisions(estimates,window,points,velocity):
    """Emit one comparison per position packet and scale with no onset hint.

    Three consecutive, valid, same-track reports are required to average the
    signed vector. Keep instantaneous results for the accuracy audit.
    """
    runs = {scale:deque(maxlen=3) for scale in SCALES}
    previous = None
    for i,(point,v) in enumerate(zip(points,velocity,strict=True)):
        estimate = estimates[i,window]
        check = compare(estimate,point,v,estimate.get('span_m'))
        current = estimate.get('track')
        for scale,key in (('reported','at_report_range_mps'),('span','span_delta_mps')):
            history = runs[scale]
            if current!=previous or key not in check:
                history.clear()
            if key not in check:
                continue
            instant = np.asarray(check[key])
            history.append(instant)
            score = float(np.linalg.norm(np.mean(history,axis=0))) if len(history)==3 else None
            yield i,scale,estimate['available_s'],instant,score
        previous = current


def score(t,change_at,end,truth,verified,window,events):
    """Check reference links after inference, including all samples supporting each vote."""
    records = {k:[] for k in SCALES}
    for i,scale,available,delta,value in events:
        records[scale].append((i,available,delta,value))
    post = t>=change_at
    reasons = Counter(verified[i,window] for i in np.flatnonzero(post))
    for scale,items in records.items():
        errors,expected,lags,signed = [],[],[],[]
        scores = []
        unverified = missed_deadline = 0
        for i,available,delta,value in items:
            if available>=end:
                missed_deadline += int(post[i])
                continue
            valid = verified[i,window]=='verified'
            if post[i]:
                if valid:
                    errors.append(float(np.linalg.norm(delta-truth[i])))
                    expected.append(float(np.linalg.norm(truth[i])))
                    lags.append(float(available-t[i]))
                    signed.append(delta)
                else:
                    unverified += 1
            if value is not None:
                clean = all(verified[j,window]=='verified' for j in range(i-2,i+1))
                scores.append((i,available,value,clean))
        def percentile(vals,q):
            return float(np.percentile(vals,q)) if vals else None
        for threshold in THRESHOLDS:
            triggered = [(i,when,clean) for i,when,x,clean in scores if x>=threshold]
            # Separate camera latency from packet time. A nominal vote can
            # arrive after the intervention without using any changed data.
            alerts = [(when,ok) for i,when,ok in triggered if post[i]]
            first = alerts[0] if alerts else None
            settled = [(when,ok) for i,when,ok in triggered if post[i-2]]
            settled_first = settled[0] if settled else None
            yield dict(window_s=window,scale=scale,threshold_mps=threshold,
                       opportunities=int(post.sum()),status=dict(reasons),verified=len(errors),
                       unverified=unverified,late=missed_deadline,
                       withheld=int(post.sum())-len(errors)-unverified-missed_deadline,
                       expected_p50=percentile(expected,50),error_p50=percentile(errors,50),
                       error_p95=percentile(errors,95),lag_p50=percentile(lags,50),
                       right_mps=percentile([v[0] for v in signed],50),
                       up_mps=percentile([v[1] for v in signed],50),
                       votes=sum(1 for i,_,_,ok in scores if post[i] and ok),
                       settled_votes=sum(1 for i,_,_,ok in scores if post[i-2] and ok),
                       early=any(not post[i] for i,_,_ in triggered),
                       pending_early=any(not post[i] and when>=change_at for i,when,_ in triggered),
                       first_unverified=bool(first and not first[1]),
                       settled_unverified=bool(settled_first and not settled_first[1]),
                       first_s=first[0]-change_at if first else None,
                       verified_s=first[0]-change_at if first and first[1] else None,
                       settled_s=settled_first[0]-change_at if settled_first and settled_first[1] else None)


def block(fleet,clip,name,seed,noise=True,cases=CASES):
    rng = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,rng)
    elapsed,t,_,_,ray,right,*_ = state
    feed,_ = make_feed(state,'noisy' if noise else 'clean',1)
    estimates = capture(clip['optical'],feed,HZ)
    verified = verify_tracks(clip,estimates)
    def motion(stamps):
        return (fleet.at(stamps+.04)[clip['actor']][:,:3]-fleet.at(stamps-.04)[clip['actor']][:,:3])/.08
    velocity,earlier = motion(t),motion(t-.2)
    jitter = np.random.default_rng(rng+1).normal(0.,.25,velocity.shape) if noise else 0.
    start = clip['optical'][0]['t']
    for case in cases:
        shift = change(velocity,earlier,ray,right,case,(-1)**seed)
        shift[elapsed<ONSET] = 0.
        truth = np.column_stack([np.sum(shift*axis,axis=1) for axis in (right,np.cross(right,ray))])
        for w in WINDOWS:
            events = decisions(estimates,w,feed.points['A'],velocity+shift+jitter)
            for row in score(t,start+ONSET,start+END,truth,verified,w,events):
                yield dict(case=case,**row)
