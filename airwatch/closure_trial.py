"""Hold position-versus-velocity consistency next to the independent optical measurements."""
from itertools import product

import numpy as np

from . import chord_trial as old,kinematic_closure as closure
from .cadence_campaign import ONSET,make_feed,signals
from .chord_velocity import bisector,weights
from .joint_motion import HZ,WINDOW,change,motion
from .rate_capture import capture,verify_tracks
from .reserve_protocol import identifier

INDEX = old.INDEX
INTEGRATED = ('side5','climb5','speed10','radial10')
EXTRA = (('delay','lag200'),('radial150','turning150'))
ARMS = (*product(old.POSITIONS,old.CASES),*EXTRA,
        *((c,'nominal') for c in INTEGRATED),*((c,c) for c in INTEGRATED))
POINTS = ('ray','span')
PART = slice(INDEX-20,INDEX+1)
LONG = slice(INDEX-35,INDEX+1)


def prepare(fleet,clip,spec):
    key = int(identifier([spec['clip'],spec['seed'],HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,key)
    elapsed,t,position,_,ray,right,*_ = state
    if elapsed[LONG][0]<ONSET:
        raise ValueError('expected post-onset observations')
    velocity = motion(fleet,clip['actor'],t)
    earlier = motion(fleet,clip['actor'],t-.2)
    observed = velocity+np.random.default_rng(key+1).normal(0.,.25,velocity.shape)
    sign = (-1)**spec['seed']
    shifts = {c:change(velocity,earlier,ray,right,c,sign) for c in (*old.CASES,'lag200')}
    # d/dt of a constant added range times the time-varying unit bearing.
    distance = np.linalg.norm(position-clip['eye'],axis=1,keepdims=True)
    shifts['turning150'] = sign*150.*(velocity-ray*(ray*velocity).sum(axis=1,keepdims=True))/distance
    first = int(np.searchsorted(elapsed,ONSET))
    for v in shifts.values():
        v[:first] = 0.
    return state,observed,shifts,sign,first


def position_feed(state,p,shifts,sign,first):
    if p not in INTEGRATED:
        return make_feed(state,'radial150' if p=='reverse150' else p,-sign if p=='reverse150' else sign)
    # Use the same local coordinate conversion and optical acquisition as the other arms.
    shift = np.zeros_like(shifts[p])
    v = shifts[p][first:]
    shift[first+1:] = np.cumsum((v[1:]+v[:-1])*.5*np.diff(state[1][first:])[:,None],axis=0)
    changed = list(state)
    changed[2] = state[2]+shift
    return make_feed(changed,'noisy',sign)[0],shift


def consistency(t,p,v):
    rows = {}
    for n in closure.LIMITS:
        s = slice(INDEX-n,INDEX+1)
        rows[str(n)] = {k:x.tolist() for k,x in closure.measure(t[s],p[s],v[s]).items()}
    return rows


def block(fleet,clip,spec):
    state,observed,shifts,sign,first = prepare(fleet,clip,spec)
    t,ray = state[1],state[4]
    results = {}
    for p in (*old.POSITIONS,*INTEGRATED):
        feed,offset = position_feed(state,p,shifts,sign,first)
        points = np.asarray(feed.points['A'])
        fits = capture(clip['optical'],feed,HZ)
        keys = [(j,WINDOW) for j in range(PART.start,PART.stop)]
        measurements = [fits[k] for k in keys]
        values = {}
        for _,c in (arm for arm in ARMS if arm[0]==p):
            v = observed+shifts[c]
            optical = old.decisions(t[PART],measurements,points[PART],v[PART])
            values[c] = (consistency(t,points,v),optical.get(20,{}))
        # Audit hidden attribution and both targets only after the measurements.
        audit = verify_tracks(clip,fits)
        links = [audit[k] for k in keys]
        for c,(actual,data) in values.items():
            expected = consistency(t,offset,shifts[c])
            target = bisector(ray[PART.start],ray[INDEX])@(weights(t[PART])@shifts[c][PART])
            result = {}
            for k in POINTS:
                x = data.get(k)
                status = ('absent' if x is None else 'wrong' if 'wrong' in links else
                          'verified' if all(v=='verified' for v in links) else 'unknown')
                result[k] = dict(status=status,value=None if x is None else x.tolist())
            results[p,c] = dict(position=p,case=c,measured=actual,expected=expected,
                                optical=result,target=target.tolist())
    return [results[k] for k in ARMS]


def match(rows,prior):
    source = {(r['position'],r['case'],r['method']):r for r in prior
              if r['intervals']==20 and r['method'] in POINTS}
    if len(source)!=96:
        raise ValueError('incomplete four-second comparator')
    for r in rows:
        p,c = r['position'],r['case']
        if p not in old.POSITIONS or c not in old.CASES:
            continue
        for k,v in r['optical'].items():
            a = source.pop((p,c,k))
            if (v['status']!=a['status'] or not np.allclose(r['target'],a['expected'],rtol=0.,atol=1.e-9)
                    or a['value'] is not None and not np.allclose(v['value'],a['value'],rtol=0.,atol=1.e-9)):
                raise ValueError('different Chord880 measurement')
    if source:
        raise ValueError('missing Chord880 arms')


def validate(spec,rows):
    if tuple((r['position'],r['case']) for r in rows)!=ARMS:
        raise ValueError('incomplete paired arms')
    ref,support,truth = {},{},{}
    def valid(x,n):
        return np.shape(x)==(n,) and np.isfinite(x).all()
    for r in rows:
        p,c = r['position'],r['case']
        if (not valid(r['target'],2) or r['target']!=truth.setdefault(c,r['target'])
                or c=='nominal' and any(r['target']) or set(r['optical'])!=set(POINTS)):
            raise ValueError('invalid optical target')
        for k,out in r['optical'].items():
            s,x = out['status'],out['value']
            if (s not in ('absent','unknown','wrong','verified') or (x is None)!=(s=='absent')
                    or x is not None and not valid(x,2) or s!=support.setdefault((p,k),s)):
                raise ValueError('invalid optical comparison')
        if support[p,'span'] not in ('absent',support[p,'ray']):
            raise ValueError('attribution changed across scales')
        for a in (r['measured'],r['expected']):
            if set(a)!=set(map(str,closure.LIMITS)) or any(set(v)!=set(closure.METHODS) for v in a.values()):
                raise ValueError('incomplete contrasts')
        for n,k in product(map(str,closure.LIMITS),closure.METHODS):
            x,y = r['measured'][n][k],r['expected'][n][k]
            if not valid(x,3) or not valid(y,3):
                raise ValueError('invalid consistency vector')
            if (p==c or p in ('noisy','east25','up10') and c=='nominal') and max(map(abs,y))>1.e-7:
                raise ValueError('coherent change did not cancel')
            error = np.subtract(x,y)
            if np.max(abs(error-ref.setdefault((n,k),error)))>1.e-6:
                raise ValueError('unpaired residual')
