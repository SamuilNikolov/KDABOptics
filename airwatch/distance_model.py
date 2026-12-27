"""Sign-equivariant optical displacement scoring on local scan candidates."""
import json
from pathlib import Path

import numpy as np

from .split_scan import FIELDS
from .split_scan_model import prepare

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/distance.json'
# Relative corrections in metres along the observed sign. Prefer zero on ties.
GRID = np.array([0.]+[s*d for d in range(2,37,2) for s in (-1.,1.)])
POLICIES = ('motion','optical','zero','bounded','direction','linear')
MODES = ('motion','optical','linear')
WIDTH = 32


def features(x):
    valid,_,_,motion,full = prepare(x)
    # Omit pre/post counts. No onset, absolute time, duration since alarm,
    # raw location, identity, heading or even sign is supplied to the model.
    motion = np.delete(motion,[9,10],axis=1)
    d = abs(x[:,FIELDS.index('distance')]).astype(float)
    scale = np.column_stack((np.log1p(d),np.log1p(x[:,FIELDS.index('sigma')]),
                             np.arcsinh((d-30.)/10.)))
    base = np.column_stack((motion,scale))
    return valid,d,base,np.column_stack((base,full[:,21:]))


def targets(d,truth,linked):
    # One binary target per action, plus a separate direction target.
    aligned = truth*np.sign(d)
    direction = (aligned>0.) & linked
    correct = abs((aligned-abs(d))[:,None]-GRID)<=5.
    return np.column_stack((direction[:,None]&correct,direction)).astype(float)


def predict(x,params):
    z = np.clip((x-np.asarray(params['mean']))/np.asarray(params['sd']),-4.,4.)
    w = params['layers']
    if len(w)==4:
        z = np.tanh(z@np.asarray(w[0])+np.asarray(w[1]))
    y = z@np.asarray(w[-2])+np.asarray(w[-1])
    return 1./(1.+np.exp(-np.clip(y,-35.,35.)))


def choose(d,p,limit=36.):
    if d.ndim!=1 or p.shape!=(len(d),len(GRID)+1) or not 0.<=limit<=36.:
        raise ValueError('invalid scoring dimensions')
    allowed = (d[:,None]+GRID>=7.) & (abs(GRID)<=limit)
    # A padded row cannot activate. Assign its score negative infinity.
    score = np.where(allowed,p[:,:-1],-np.inf)
    i = np.argmax(score,axis=1)
    return score[np.arange(len(d)),i],d+GRID[i]


def decisions(x,models):
    valid,d,base,full = features(x)
    sign = np.sign(x[:,FIELDS.index('distance')])
    out = {}
    def record(k,value,amount):
        out[k] = (np.where(valid,value,-np.inf),amount*sign)
    for name in MODES:
        p = predict(base if name=='motion' else full,models[name])
        value,amount = choose(d,p)
        record(name,value,amount)
        if name=='optical':
            record('zero',p[:,0],d)
            record('bounded',*choose(d,p,6.))
            record('direction',value*p[:,-1],amount)
    return out


def validate(spec):
    if (spec['version']!=1 or spec['fields']!=list(FIELDS) or spec['grid']!=GRID.tolist()
            or spec['alpha']!=.02):
        raise ValueError('incompatible distance model')
    for name in MODES:
        data = spec['models'][name]
        n = 22 if name=='motion' else 31
        shapes = [(n,WIDTH),(WIDTH,),(WIDTH,len(GRID)+1),(len(GRID)+1,)]
        if name=='linear':
            shapes = [(n,len(GRID)+1),(len(GRID)+1,)]
        for v,shape in zip([data['mean'],data['sd'],*data['layers']],[(n,),(n,),*shapes],strict=True):
            a = np.asarray(v,float)
            if a.shape!=shape or not np.isfinite(a).all():
                raise ValueError('invalid distance coefficient')
        if np.any(np.asarray(data['sd'])<=0.):
            raise ValueError('bad normalization')
    if not all(0.<=spec['cuts'][k]<=1. for k in POLICIES):
        raise ValueError('invalid cutoff')
    return spec


def load(path=MODEL):
    return validate(json.loads(path.read_text(encoding='utf8')))
