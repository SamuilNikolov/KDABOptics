"""Fixed-time, paired comparison of optical displacement and angular derivatives."""
from itertools import product

import numpy as np

from .bearing_rate import plane
from .cadence_campaign import ONSET,make_feed,signals
from .chord_velocity import INTERVALS,Observer,POINTS,SCALES,bisector,weights
from .joint_motion import HZ,WINDOW,change,motion
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier
from .scale_velocity import residuals

INDEX = 73
POSITIONS = ('noisy','radial150','reverse150','east25','up10','delay')
CASES = ('nominal','side2','side5','climb2','climb5','speed10','radial10','course5')
DERIVATIVES = ('rate_ray','rate_span')
METHODS = SCALES+DERIVATIVES
FIXED = POINTS+DERIVATIVES


def decisions(t,fits,points,velocity):
    """One decision at the final stamp. No reference data or onset enters here."""
    if not len(t)==len(fits)==len(points)==len(velocity)==max(INTERVALS)+1:
        raise ValueError('expected one complete test window')
    engine = Observer()
    rates = []
    for s,f,p,v in zip(t,fits,points,velocity,strict=True):
        data = engine.push(s,f,p,v)
        r = residuals(f,p,v)
        rates.append({k:plane(np.asarray(f['ray_enu'])).T@r[k] for k in POINTS if k in r})
    # Transport tangent vectors back to ENU before projecting their integral
    # into the endpoint plane. The instantaneous radial term remains omitted.
    for n,results in data.items():
        b = bisector(fits[-n-1]['ray_enu'],fits[-1]['ray_enu'])
        w = weights(t[-n-1:])
        for k in POINTS:
            if all(k in r for r in rates[-n-1:]):
                results['rate_'+k] = b@(w@np.array([r[k] for r in rates[-n-1:]]))
    return data


def score(t,ray,delta,results,links):
    """Audit attribution across the entire interval, including interior fits."""
    for n in INTERVALS:
        part = slice(-n-1,None)
        expected = bisector(ray[-n-1],ray[-1])@(weights(t[part])@delta[part])
        support = links[part]
        for method in METHODS:
            v = results.get(n,{}).get(method)
            status = ('absent' if v is None else 'wrong' if 'wrong' in support else
                      'verified' if all(a=='verified' for a in support) else 'unknown')
            yield dict(intervals=n,method=method,status=status,expected=expected.tolist(),
                       value=None if v is None else v.tolist())


def block(fleet,clip,name,seed):
    key = int(identifier([name,seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    elapsed,t,_,_,ray,right,*_ = state
    velocity = motion(fleet,clip['actor'],t)
    lagged = motion(fleet,clip['actor'],t-.2)
    noise = np.random.default_rng(key+1).normal(0.,.25,velocity.shape)
    sign = (-1)**seed
    part = slice(INDEX-max(INTERVALS),INDEX+1)
    if elapsed[part][0]<ONSET:
        raise ValueError('expected a fully changed interval')
    shifts = {c:change(velocity,lagged,ray,right,c,sign)[part] for c in CASES}
    for p in POSITIONS:
        feed,_ = make_feed(state,'radial150' if p=='reverse150' else p,
                         -sign if p=='reverse150' else sign)
        estimates = capture(clip['optical'],feed,HZ)
        keys = [(i,WINDOW) for i in range(part.start,part.stop)]
        fits = [estimates[k] for k in keys]
        data = {c:decisions(t[part],fits,feed.points['A'][part],(velocity+noise)[part]+shift)
                for c,shift in shifts.items()}
        audit = verify_tracks(clip,estimates)
        links = [audit[k] for k in keys]
        for c,results in data.items():
            for row in score(t[part],ray[part],shifts[c],results,links):
                yield dict(position=p,case=c,**row)


def validate(spec,rows):
    if [(r['position'],r['case'],r['intervals'],r['method']) for r in rows]!=list(
            product(POSITIONS,CASES,INTERVALS,METHODS)):
        raise ValueError('incomplete chord comparisons')
    truth,observed,values = {},{},{}
    for row in rows:
        p,c,n,k,s,y,v = (row[f] for f in ('position','case','intervals','method','status','expected','value'))
        if (s not in ('absent','wrong','unknown','verified') or (v is None)!=(s=='absent')
                or any(np.shape(a)!=(2,) or not np.isfinite(a).all() for a in (y,v) if a is not None)
                or y!=truth.setdefault((c,n),y) or c=='nominal' and any(y)):
            raise ValueError('bad velocity result or reference')
        requirement = 'rate_span' if k=='rate_span' else 'span' if k in ('span','span10','span20','segment') else 'ray'
        if s!=observed.setdefault((p,n,requirement),s):
            raise ValueError('velocity changed optical support')
        if v is not None:
            values[p,c,n,k] = float(np.linalg.norm(v))
    for p,c,n in product(POSITIONS,CASES,INTERVALS):
        if observed[p,n,'rate_span']!='absent' and observed[p,n,'rate_span']!=observed[p,n,'span']:
            raise ValueError('missing endpoint span')
        if observed[p,n,'span']=='absent':
            continue
        if observed[p,n,'span']!=observed[p,n,'ray']:
            raise ValueError('different support audit')
        for order in (('free','span20','span10','span'),('free','segment','ray'),('segment','span')):
            a = [values[p,c,n,k] for k in order]
            if any(x>y+1.e-8 for x,y in zip(a,a[1:])):
                raise ValueError('invalid profile order')
