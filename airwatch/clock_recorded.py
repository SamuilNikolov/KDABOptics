"""Score the same fixed packet in every recording, with no search over timing or identity."""
from itertools import product

import numpy as np

from .cadence_campaign import END,ONSET,make_feed,signals
from .clock_stream import Window
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier

HZ = 5
DURATIONS = (4.,6.)
BOUNDS = (0.,.25)
CASES = ('noisy','delay','east25','north25','up10','mixed','side10','side25','radial150','drift2')
# Choose packet number before looking at the recording. At 5 Hz it falls
# near 14.64 s, allowing one second of later camera exposures before EOF.
INDEX = 73


def settings():
    return product(CASES,DURATIONS,BOUNDS)


def recorded_feed(state,case,sign):
    if case not in CASES:
        raise ValueError('unexpected position intervention')
    if case=='mixed':
        # Change reported positions only. Add the same northward error to
        # delayed coordinates as in the paired north25 case.
        modified = list(state)
        modified[3] = state[3]+np.array([0.,25.*sign,0.])
        return make_feed(modified,'delay',sign)
    return make_feed(state,case,sign)


def endpoint(estimates,feed,duration,index=INDEX):
    """Estimator input ends at the last exposure supporting the chosen packet."""
    w = Window(HZ,duration)
    for i in range(index+1):
        r = w.push(feed.stamps['A'][i],feed.points['A'][i],estimates[i,2.])
    if r['status']!='ready':
        return r,None
    return r,{b:w.solve(3.,b) for b in BOUNDS}


def attribution(links,n,index=INDEX):
    if not 12<=n<=index+1:
        raise ValueError('invalid clock support')
    support = [links[i,2.] for i in range(index+1-n,index+1)]
    if any(k not in ('verified','wrong','unknown') for k in support):
        raise ValueError('unexpected missing clock samples')
    return 'wrong' if 'wrong' in support else 'unknown' if 'unknown' in support else 'verified'


def score(case,sign,duration,end,solutions,links,begin,available):
    """Label failed correspondence without retrying, deleting or replacing the fit."""
    linked = attribution(links,end['samples']) if solutions else 'unavailable'
    lag = available-begin if solutions else None
    if solutions and (end['from_s']<begin+ONSET or not 0<=lag<END):
        raise ValueError('measurement outside intervention')
    target = {'noisy':[0.,0.,0.],'delay':[0.,0.,0.],'up10':[0.,0.,10.*sign],
              'east25':[25.*sign,0.,0.],'north25':[0.,25.*sign,0.],
              'mixed':[0.,25.*sign,0.]}.get(case)
    actual = -.2 if case in ('mixed','delay') else 0.
    for bound in BOUNDS:
        solution = solutions[bound] if solutions else {}
        status = solution.get('status',end['status'])
        usable = status in ('partial','conditional')
        valid = usable and linked=='verified'
        row = dict(case=case,duration=duration,bound=bound,status=status,link=linked,
                   decision_s=lag,alert=usable and solution['position_score']>=4.,
                   valid=valid,cover=None,excludes=None,width_s=None,error_m=None,up_error_m=None)
        if valid:
            lo,hi = solution['interval_s']
            row.update(cover=lo<=actual<=hi,excludes=solution['shift_excludes_zero'],width_s=hi-lo)
            if status=='conditional' and target is not None:
                error = np.subtract(solution['enu_m'],target)
                row.update(error_m=float(np.linalg.norm(error)),up_error_m=abs(float(error[2])))
        yield row


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    start = clip['optical'][0]['t']
    sign = (-1)**seed
    for case in CASES:
        feed,_ = recorded_feed(state,case,sign)
        estimates = capture(clip['optical'],feed,HZ)
        fits = {d:endpoint(estimates,feed,d) for d in DURATIONS}
        # All fits are final before consulting any reference labels.
        links = verify_tracks(clip,estimates)
        when = estimates[INDEX,2.].get('available_s')
        for duration,(end,solutions) in fits.items():
            yield from score(case,sign,duration,end,solutions,links,start,when)
