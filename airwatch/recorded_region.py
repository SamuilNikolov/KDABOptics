"""Replay interval estimates against the original support of each saved synthetic track."""
from collections import Counter

import numpy as np

from .cadence_campaign import ONSET,END,signals
from .clock_recorded import CASES,HZ,recorded_feed
from .gap_evidence import aligned
from .region_stream import METHODS,RollingRegion
from .reserve_protocol import identifier
from .transverse_region import required


def estimate(frames,feed,method):
    monitor = RollingRegion(HZ,method)
    return [(p,monitor.push(p)) for p in aligned(frames,feed,HZ)]


def reference(state,delta,case):
    """Measure the non-timing part only, projected across the changing true sightline."""
    elapsed,_,position,delayed,ray,right,*_ = state
    error = delta.copy()
    if case in ('mixed','delay'):
        active = elapsed>=ONSET
        error[active] -= (delayed-position)[active]
    return np.stack([np.sum(axis*error,axis=1) for axis in (right,np.cross(right,ray))],axis=1)


def attribution(clip,history):
    """Only observations used by the estimator need to match the frozen synthetic labels."""
    refs = []
    for p,_ in history:
        obs = p.observation
        if obs is None:
            refs.append(None)
            continue
        frame = clip['optical'][p.frame]
        lookup = {o['track']:r for o,r in zip(frame['observations'],clip['targets'][p.frame],strict=True)}
        refs.append(lookup[obs['track']])
    for i,(p,row) in enumerate(history):
        if row['status']!='measured':
            yield row['status']
            continue
        left = i+1-row['samples']
        if (left<0 or history[left][0].stamp!=row['first_s'] or p.stamp!=row['last_s']
                or any(q.epoch!=p.epoch or q.observation is None or q.observation['track']!=row['track']
                       for q,_ in history[left:i+1])):
            raise ValueError('inconsistent rolling packet support')
        group = refs[left:i+1]
        yield ('wrong' if any(x and x!=clip['actor'] for x in group)
               else 'unknown' if not all(group) else 'verified')


def score(clip,state,truth,history):
    elapsed,t = state[:2]
    if [p.stamp for p,_ in history]!=list(t[:len(history)]):
        raise ValueError('report schedule changed')
    start = clip['optical'][0]['t']
    labels = list(attribution(clip,history))
    counts = Counter()
    errors,lower,upper,expected,scales = [],[],[],[],[]
    first = None
    early = False
    for i,(p,r) in enumerate(history):
        if elapsed[i]<ONSET:
            early |= r.get('persistent',False)
            continue
        if p.available>=start+END:
            counts['late'] += 1
            continue
        label = labels[i]
        counts[label] += 1
        if r.get('persistent') and first is None:
            # Never replace an unsupported first response with a later verified one.
            first = (p.available-start-ONSET,label=='verified' and labels[i-1]=='verified')
        if label!='verified':
            continue
        target = truth[i+1-r['samples']:i+1].mean(axis=0)
        norm = float(np.linalg.norm(target))
        counts['uncovered'] += int(required(r,target)>r['multiplier']+1.e-8)
        counts['low_failures'] += int(r['lower_m']>norm+1.e-7)
        counts['high_failures'] += int(r['upper_m']<norm-1.e-7)
        if elapsed[i]>=ONSET+5.:
            errors.append(float(np.linalg.norm(r['center_m']-target)))
            expected.append(norm)
            lower.append(r['lower_m'])
            upper.append(r['upper_m'])
            scales.append(r['inflation'])
    counts['late'] += int(np.sum(elapsed[len(history):]>=ONSET))
    def median(items):
        return float(np.median(items)) if items else None
    return dict(early=early,raw_s=first[0] if first else None,
                verified_s=first[0] if first and first[1] else None,
                late_n=len(errors),late_error_m=median(errors),late_truth_m=median(expected),
                late_lower_m=median(lower),late_upper_m=median(upper),late_inflation=median(scales),
                counts=dict(counts))


def block(fleet,clip,name,seed):
    state = signals(fleet,clip,HZ,int(identifier([name,seed,HZ,'cadence836'])[:12],16))
    for case in CASES:
        feed,delta = recorded_feed(state,case,(-1)**seed)
        for method in METHODS:
            history = estimate(clip['optical'],feed,method)
            truth = reference(state,delta,case)
            yield dict(case=case,method=method,**score(clip,state,truth,history))
