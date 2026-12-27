"""Current signed limits with or without a position timestamp and surveyed rays."""
import json
from pathlib import Path

import numpy as np

from . import aid_trials as study
from .anchor_floor import pack,targets
from .history_floor import LEVELS,credit,lower,maxima,predict,quantile
from .rebound import FEATURES
from .rebound_model import features
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/aids.json'
MODES = ('raw','camera','clock','both')
METHODS = ('ray','motion','verified','match','intersection','fusion','learn_ray','learn_step')
LEARN = ('learn_ray','learn_step')


def extract(rows,x,ns,clock):
    """clock means input was already projected using the attached timestamp."""
    q = pack(rows,x,ns)
    d = q['direct'] if clock else q['centered']
    scale,speed = q['sigma'],q['speed']
    active = q['active']
    h,s = q['step'],q['spread']
    enabled = x[:,0,FEATURES.index('uncertainty')]>0.
    motion = active & enabled & (abs(h)>=7.)
    verified = active & q['history']
    match = verified & (h*d>0.)
    # Combine as a point estimate only. The observations share position
    # noise, so do not assume independent errors for the final allowance.
    blend = (h*scale**2+d*s**2)/(scale**2+s**2)
    pair = q['paired']
    prev = np.maximum(0,np.arange(len(rows))-1)
    recent = np.where(pair,d[prev],0.)
    eye = features(x)[-1][:,0]
    sign = np.sign(d)
    a = np.column_stack((sign,np.arcsinh(d/scale),np.arcsinh(abs(d)/scale),
                         np.arcsinh(speed/scale),np.log(scale),rows[:,13],pair,
                         np.arcsinh(recent/scale),np.arcsinh(abs(d-recent)/scale),
                         np.arcsinh(sign*recent/scale),enabled,verified,
                         np.arcsinh(sign*h/s),np.arcsinh((d-h)/scale),
                         np.arcsinh(abs(d-h)/scale),np.arcsinh(np.sign(h)*d/scale),eye))
    return dict(ray=(d,scale,active),motion=(h,s,motion),verified=(h,s,verified),
                match=(h,s,match),intersection=(np.sign(d)*np.minimum(abs(h),abs(d)),s,match),
                fusion=(blend,s,match),learn_ray=(d,scale,active),learn_step=(h,s,match),
                features=a)


def fit(training,truth):
    out = {}
    for key in LEARN:
        d,s,valid = training[key]
        y = (abs(d)-credit(d,truth))/s
        out[key] = quantile(training['features'][valid],y[valid])
    return out


def components(inputs,weights):
    for key in METHODS:
        d,scale,active = inputs[key]
        budget = scale*predict(inputs['features'],weights[key]) if key in LEARN else 0.
        yield key,(d,budget,scale,active)


def take(dataset,which):
    meta,rows,x,ns = dataset
    if len(ns)%3 or which.shape!=(len(ns)//3,) or which.dtype!=bool:
        raise ValueError('expected complete triples')
    selected = np.repeat(which,3)
    mask = selected[owners(ns)]
    return meta[mask],rows[mask],x[mask],ns[selected]


def select(dataset,case):
    j = study.CASES.index(case)
    if len(dataset[-1])%(len(study.CASES)*3):
        raise ValueError('incomplete study')
    return take(dataset,np.arange(len(dataset[-1])//3)%len(study.CASES)==j)


def equipment(case):
    if case not in study.CASES:
        raise ValueError('unknown configuration')
    return case if case in MODES else 'both'


def partition(dataset,train):
    stop = 24*len(study.clips('train'))*len(study.CASES)
    subset = np.arange(len(dataset[-1])//3)<stop
    return take(dataset,subset if train else ~subset)


def tables(dataset,case):
    meta,rows,x,ns = select(dataset,case)
    return extract(rows,x,ns,equipment(case) in ('clock','both')),targets(meta),ns


def thresholds(peak):
    scores = np.sort(peak)
    out = []
    for alpha in LEVELS:
        rank = int(np.ceil((len(scores)+1)*(1.-alpha)))
        if rank>len(scores) or not np.isfinite(scores[rank-1]):
            raise ValueError('insufficient calibration')
        out.append(max(0.,float(scores[rank-1])))
    return out


def build(folder):
    dev = study.data(folder,'dev')
    train,cal = partition(dev,True),partition(dev,False)
    weights = {mode:fit(*tables(train,mode)[:2]) for mode in MODES}
    peaks = {}
    for case in study.CASES:
        inp,truth,ns = tables(cal,case)
        peak = {}
        for key,(d,b,s,valid) in components(inp,weights[equipment(case)]):
            excess = (abs(d)-b-credit(d,truth))/s
            peak[key] = maxima(np.where(valid,excess,-np.inf),ns,1)
        peaks[case] = peak
    # Keep the same nominal both-aids regression for all five transfer
    # conditions. Only this optional stress calibration sees those conditions.
    peaks['stress'] = {k:np.maximum.reduce([peaks[c][k] for c in study.CASES
                                           if equipment(c)=='both']) for k in METHODS}
    cuts = {mode:{k:thresholds(peaks[mode][k]) for k in METHODS}
            for mode in (*MODES,'stress')}
    return validate(dict(version=1,levels=list(LEVELS),weights=weights,cuts=cuts))


def validate(spec):
    if spec['version']!=1 or spec['levels']!=list(LEVELS):
        raise ValueError('wrong model format')
    for mode in MODES:
        for key in LEARN:
            for k in ('center','sd','coef'):
                v = np.asarray(spec['weights'][mode][key][k],float)
                if (v.shape!=(34+int(k=='coef'),) or not np.isfinite(v).all()
                        or k=='sd' and (v<=0.).any()):
                    raise ValueError('invalid model parameters')
    for mode in (*MODES,'stress'):
        for key in METHODS:
            cuts = np.asarray(spec['cuts'][mode][key],float)
            if (cuts.shape!=(len(LEVELS),) or not np.isfinite(cuts).all()
                    or (cuts<0.).any() or np.any(np.diff(cuts)>0.)):
                raise ValueError('invalid calibration')
    return spec


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec


def limits(inp,spec,mode,level,stress=False):
    if mode not in MODES or stress and mode!='both':
        raise ValueError('unknown equipment')
    cuts = spec['cuts']['stress' if stress else mode]
    return {k:lower(part,cuts[k][level]) for k,part in components(inp,spec['weights'][mode])}
