"""Opportunity ceiling from received packet times alone. This does not predict detections."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np

from flight import Fleet
from .cadence_campaign import ONSET,schedule,signals
from .reserve_protocol import identifier
from .step_campaign import design
from .step_evidence import StepHistory
from .step_replay import verified_clip


def reason(times,change,model,max_gap):
    """Opportunity at first changed packet for a fit with two neighboring scores."""
    t = np.asarray(times,float)
    if (t.ndim!=1 or not np.isfinite(t).all() or np.any(np.diff(t)<=0)
            or not np.isfinite(change) or not np.isfinite(max_gap) or max_gap<=0):
        raise ValueError('invalid schedule')
    k = int(np.searchsorted(t,change))
    if k==len(t):
        return 'undelivered'
    left,right = k-model.before-1,k+model.after+1
    if left<0 or right>len(t):
        return 'history'
    if t[k]-t[k-1]>max_gap:
        return 'at_change'
    if np.any(np.diff(t[left:k])>max_gap):
        return 'before'
    if np.any(np.diff(t[k:right])>max_gap):
        return 'after'
    return 'eligible'


def availability(source):
    plan = design(source)
    clips = {n:verified_clip(source,n) for n in plan['clips']}
    fleet = Fleet()
    result = defaultdict(Counter)
    for seed,name,hz in schedule(clips,plan['repeats']):
        clip = clips[name]
        state = signals(fleet,clip,hz,int(identifier([name,seed,hz,'cadence836'])[:12],16))
        stamps = state[1]
        times = stamps[(~state[-1])&(stamps<=clip['optical'][-1]['t'])]
        change = clip['optical'][0]['t']+ONSET
        model = StepHistory(hz)
        for intervals in (1.5,2.25,3.25):
            result[hz,intervals][reason(times,change,model,intervals/hz)] += 1
    return [dict(hz=hz,gap_intervals=g,windows=sum(v.values()),
                 **{name:v[name] for name in ('undelivered','history','at_change','before','after','eligible')})
            for (hz,g),v in sorted(result.items())]


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    args = p.parse_args()
    for row in availability(args.source):
        print(row)
