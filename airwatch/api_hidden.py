"""Train and calibrate causal API-only screens and conservative signed magnitudes."""
import json

import numpy as np

from . import api_hidden_trials as study
from . import api_transport as transport
from . import blind_band as band
from . import relative_clock as short
from .aid_floor import thresholds
from .anchor_floor import targets
from .history_floor import credit,lower,maxima,predict,quantile
from .speed_gate_train import logistic

MODEL = band.MODEL.with_name('api_hidden.json')
SCREEN = short.METHODS
LIMIT = ('single_ray','multi_ray','early_pair','neural','tails','agreement','quantile')
LEVELS = ('control','excess')


def prepare(dataset):
    meta,rows,x,ns = dataset
    return transport.features(rows,ns),targets(meta),rows,ns


def train(dataset):
    q,truth,rows,ns = prepare(dataset)
    # Treat only the stated comparison times as known. No receiver or sample tag.
    examples,labels = [],[]
    for _,end,d,r,_,_,x in short.windows(rows,ns,rows[:,2]):
        keep = (abs(d)>10.)&(r*d>0.)&(abs(r)>5.)
        correct = truth['verified'][end]&(truth['current'][end]*np.sign(d)>10.)
        examples.append(x[keep])
        labels.append(correct[keep])
    ok = q['valid']&truth['verified']
    unit = np.hypot(q['unit'],.9*q['speed'])
    error = (truth['current']-q['level'])/unit
    net = band.fit_net(q['x'][ok],error[ok])
    d = q['level']+.9*q['speed']
    excess = (abs(d)-credit(d,truth))/unit
    active = q['valid']
    return dict(classifier=logistic(np.concatenate(examples),np.concatenate(labels)),
                net=net,allowance=quantile(q['x'][active],excess[active]))


def methods(q,w):
    v,y,g,active = q['speed'],q['level'],q['step'],q['valid']
    center = y+.9*v
    ray = q['ray']+.9*v
    s = np.hypot(q['unit'],.9*v)
    a,b,c = (y[:,None]+s[:,None]*band.quantiles(q['x'],w['net'])).T
    width = np.hypot(5.,.5*(c-a))
    nearest = np.maximum(0.,a)+np.minimum(0.,c)
    yield 'single_ray',(ray,.9*v,q['sigma'],active),ray
    yield 'multi_ray',(center,.9*v,q['unit'],active),center
    step_scale = np.sqrt(18.+(.13*v)**2+q['span']**2)
    yield 'early_pair',(g,0.,step_scale,active&(g*center>0.)&(q['count']>=3)),g
    yield 'neural',(b,0.,width,active),b
    yield 'tails',(nearest,0.,width,active),b
    same = (b*center>0.)&(b*g>0.)
    yield 'agreement',(b,0.,width,active&same),b
    budget = predict(q['x'],w['allowance'])*s
    yield 'quantile',(center,budget,s,active),b


def calibrate(dataset,w):
    q,truth,rows,ns = prepare(dataset)
    cuts = {k:{} for k in LEVELS}
    for key,part,_ in methods(q,w):
        d,b,s,active = part
        excess = np.where(active,(abs(d)-b-credit(d,truth))/s,-np.inf)
        cuts['excess'][key] = thresholds(maxima(excess,ns,9))[0]
        score = np.where(active,(abs(d)-b-10.)/s,0.)
        # Only the zero-shifted histories set a control cutoff.
        who = short.owners(ns)
        cuts['control'][key] = thresholds(maxima(np.where(who%3==0,score,0.),ns,9))[0]
    for key,peaks in short.peaks(rows,ns,rows[:,2],w['classifier']).items():
        cuts['control'][key] = thresholds(peaks)[0]
    return cuts


def build(root):
    training,calibration = band.partition(study.data(root/'ApiHidden','dev'))
    w = train(training)
    return validate(dict(version=1,weights=w,cuts=calibrate(calibration,w)))


def validate(spec):
    if spec['version']!=1 or set(spec['cuts'])!=set(LEVELS):
        raise ValueError('unknown model format')
    w = spec['weights']
    net = w['net']
    for name,params,n,offset in (('classifier',('mean','sd','coef'),len(short.FEATURES),0),
                                 ('allowance',('center','sd','coef'),band.WIDTH,1),
                                 ('net',('center','sd'),band.WIDTH,0)):
        for k in params:
            v = np.asarray(w[name][k],float)
            if (v.shape!=(n+offset*int(k=='coef'),) or not np.isfinite(v).all()
                    or k=='sd' and (v<=0.).any()):
                raise ValueError('invalid learned coefficients')
    if not np.isfinite(w['classifier']['intercept']):
        raise ValueError('invalid intercept')
    sizes = [(band.WIDTH,band.HIDDEN),(band.HIDDEN,),(band.HIDDEN,3),(3,)]
    for a,shape in zip(net['params'],sizes,strict=True):
        if np.shape(a)!=shape or not np.isfinite(a).all():
            raise ValueError('invalid network')
    for mode,table in spec['cuts'].items():
        if set(table)!=set(LIMIT+(SCREEN if mode=='control' else ())):
            raise ValueError('missing methods')
        if not all(np.isfinite(v) and v>=0. for v in table.values()):
            raise ValueError('invalid cutoffs')
    return spec


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')


def streams(rows,ns,spec):
    w,cuts = spec['weights'],spec['cuts']
    for key,end,z,d in short.streams(rows,ns,rows[:,2],w['classifier']):
        take = z>cuts['control'][key]
        yield 'control',key,end[take],None,d[take]
    q = transport.features(rows,ns)
    for key,part,point in methods(q,w):
        for label,table in cuts.items():
            d = lower(part,table[key])
            end = np.flatnonzero(abs(d)>10.)
            value = np.sign(d[end])*np.maximum(abs(d[end]),np.sign(d[end])*point[end])
            yield label,key,end,(d[end] if label=='excess' else None),value
