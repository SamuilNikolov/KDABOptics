"""Signed lower limits when a report lacks its original measurement time."""
import json
from pathlib import Path

import numpy as np

from . import untimed_trials as study
from .aid_cycle_floor import progress
from .aid_distance import huber
from .aid_floor import extract as linked,targets,thresholds
from .history_floor import LEVELS,credit,lower,maxima,predict,quantile

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/untimed.json'
METHODS = ('step','ray','pair','overlap','bracket','fit_step','fit_ray','fit_pair','residual')
LEARN = ('fit_step','fit_ray','fit_pair','residual')


def summarize(rows,x,ns):
    basic = linked(rows,x,ns,False)
    d,ray_scale,active = basic['ray']
    h,step_scale,ok = basic['verified']
    first,second,span,count = progress(rows,ns,active)
    g = .5*(first+second)
    speed = np.linalg.norm(rows[:,6:9],axis=1)
    spread = np.hypot(np.hypot(4.,.13*speed),.8*span)
    # The ray has a nominal 250 ms centering. If extra age could be
    # anywhere in [0,1.2] seconds, its midpoint is another 600 ms.
    wide = 1.2*speed
    center = d+.5*wide
    agree = (count>=3)&(center*g>0.)
    overlap = np.sign(center)*np.minimum(abs(g),abs(center))
    # Either endpoint can carry the full extra age, so the difference
    # admits a signed time change in [-1.2,1.2].
    bracket = np.maximum(0.,np.minimum(abs(g)-wide,abs(center)-.5*wide))
    # An approximate early offset inferred from two displacements.
    offset = g-d
    start = np.clip(offset,0.,wide)
    level = g+.5*wide-start
    z = np.column_stack((span,count,speed,g,h,center,d,abs(g),abs(h),abs(center),
                         offset,start,level,np.arcsinh(g/spread),
                         np.arcsinh((first-second)/spread),np.arcsinh((g-h)/spread),
                         np.arcsinh(offset/ray_scale),np.arcsinh(level/spread),
                         np.arcsinh(bracket/spread),np.sign(g)))
    return dict(speed=speed,ray=(center,ray_scale,active),step=(h,step_scale,ok),
                pair=(g,spread,agree),overlap=(overlap,spread,agree),
                bracket=(overlap,abs(overlap)-bracket,spread,agree),
                features=np.column_stack((basic['features'],z)),basic=basic)


def corrected(q,w):
    z = q['features']
    h,s,ok = q['pair']
    change = w['coef'][0]+np.clip((z-w['center'])/w['sd'],-5.,5.)@w['coef'][1:]
    return np.sign(h)*np.maximum(0.,abs(h)+change),s,ok


def channels(q,w):
    for k in LEARN:
        yield k,corrected(q,w) if k=='residual' else q[k[4:]]


def components(q,weights):
    for key in ('step','ray','pair','overlap'):
        d,s,active = q[key]
        yield key,(d,0.,s,active)
    yield 'bracket',q['bracket']
    for key,(d,s,active) in channels(q,weights['point']):
        budget = predict(q['features'],weights[key])*s
        yield key,(d,budget,s,active)


def build(folder):
    meta,rows,x,ns = study.data(folder,'dev')
    labels = targets(meta)
    q = summarize(rows,x,ns)
    ncase = len(study.CASES)
    stride = len(study.clips('train'))*3*ncase
    middle = ns[:stride*12].sum()
    stop = stride*24
    end = ns[:stop].sum()
    index = np.arange(len(rows))
    d,_,valid = q['pair']
    use = valid & (index<middle)
    weights = dict(point=huber(q['features'][use],(credit(d,labels)-abs(d))[use]))
    for k,(d,s,active) in channels(q,weights['point']):
        mask = active & (index<end)
        if k=='residual':
            mask &= index>=middle
        y = (abs(d)-credit(d,labels))/s
        weights[k] = quantile(q['features'][mask],y[mask])
    cuts = {}
    for k,(d,b,s,active) in components(q,weights):
        excess = (abs(d)-b-credit(d,labels))/s
        peak = maxima(np.where(active,excess,-np.inf)[end:],ns[stop:],ncase)
        cuts[k] = thresholds(peak)
    return validate(dict(version=1,levels=list(LEVELS),cuts=cuts,weights=weights))


def validate(spec):
    if spec['version']!=1 or spec['levels']!=list(LEVELS):
        raise ValueError('changed model layout')
    for k in ('point',*LEARN):
        for name in ('center','sd','coef'):
            a = np.asarray(spec['weights'][k][name],float)
            if (a.shape!=(54+int(name=='coef'),) or not np.isfinite(a).all()
                    or name=='sd' and (a<=0.).any()):
                raise ValueError('invalid parameters')
    for key in METHODS:
        c = np.asarray(spec['cuts'][key],float)
        if (c.shape!=(len(LEVELS),) or not np.isfinite(c).all()
                or (c<0.).any() or np.any(np.diff(c)>0.)):
            raise ValueError('invalid calibration')
    return spec


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,indent=2,allow_nan=False)
        f.write('\n')
    return spec


def limits(q,spec,j):
    for key,part in components(q,spec['weights']):
        yield key,lower(part,spec['cuts'][key][j]),part
