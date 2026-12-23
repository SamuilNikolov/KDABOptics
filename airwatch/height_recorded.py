"""Causal component estimates on image tracks at the frozen Clock846 endpoint."""
import numpy as np

from .cadence_campaign import ONSET,signals
from .clock_recorded import (CASES as BASE,DURATIONS,HZ,INDEX,Window,attribution,recorded_feed)
from .height_trial import ARMS,evaluate
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier

CONTROLS = dict(up10='noisy',up25='noisy',up_delay='delay',up_drift='drift2',up_side='side25')
CASES = (*BASE,'up25','up_delay','up_drift','up_side')


def reports(state,case,sign):
    """Alter only the simulator's report channel. Preserve original jitter and noise."""
    if case in BASE:
        return recorded_feed(state,case,sign)[0]
    if case not in CONTROLS:
        raise ValueError('unsupported vertical intervention')
    other = list(state)
    up = np.where(state[0]>=ONSET,sign*(25. if case=='up25' else 10.),0.)
    other[6] = state[6]+up[:,None]*[0.,0.,1.]
    return recorded_feed(other,CONTROLS[case],sign)[0]


def endpoint(estimates,feed,duration):
    window = Window(HZ,duration)
    for i in range(INDEX+1):
        end = window.push(feed.stamps['A'][i],feed.points['A'][i],estimates[i,2.])
    if end['status']!='ready':
        return end,[dict(arm=arm,mode=None,status='unavailable',valid=False,sign=0,
                         low_m=None,high_m=None,estimate_m=None,scatter=None) for arm in ARMS]
    t,_,_,r,v,p,_,_ = zip(*window.samples)
    return end,list(evaluate(t,r,v,p,3.))


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    start = clip['optical'][0]['t']
    sign = (-1)**seed
    for case in CASES:
        feed = reports(state,case,sign)
        estimates = capture(clip['optical'],feed,HZ)
        fitted = {d:endpoint(estimates,feed,d) for d in DURATIONS}
        # No reference correspondence or intervention magnitude enters the fits.
        labels = verify_tracks(clip,estimates)
        up = sign*(25. if case=='up25' else 10.) if case in CONTROLS else 0.
        for d,(end,rows) in fitted.items():
            ready = end['status']=='ready'
            link = attribution(labels,end['samples']) if ready else 'unavailable'
            if ready and end['from_s']<start+ONSET:
                raise ValueError('incomplete intervention history')
            decision = estimates[INDEX,2.]['available_s']-start if ready else None
            for r in rows:
                yield dict(case=case,duration=d,link=link,decision_s=decision,
                           expected_m=None if case=='radial150' else up,**r)
