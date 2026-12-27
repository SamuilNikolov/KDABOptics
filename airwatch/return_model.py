"""Contrast useful optical responses directly with unshifted controls."""
import json
from pathlib import Path

import numpy as np

from .rebound import FEATURES,POLICIES
from .rebound_model import ALPHA,MODES,data,features,thresholds
from .rebound_trials import CASES,META
from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/return.json'
METHODS = ('elapsed','margin','motion','contrast','quality','balance','consensus')


def banks(x):
    """Only the current prefix, without decision ticks, identity or labels."""
    d,active,_,motion,camera = features(x)
    # Fix the returned distance across all rankings. The other hypotheses
    # may provide evidence against a spatial interpretation.
    distance = d[:,0]
    magnitude = abs(distance)
    sigma = np.maximum(.1,x[:,0,FEATURES.index('uncertainty')])
    speed = np.maximum(1.,x[:,0,FEATURES.index('speed')])
    elapsed = magnitude/speed
    margin = (magnitude-.75*speed)/sigma
    disagreement = np.max(abs(d[:,1:]-distance[:,None]),axis=1)
    extra = np.column_stack((np.arcsinh(elapsed),np.minimum(elapsed,.75),
                             np.arcsinh(margin),np.minimum(margin,0.),
                             np.maximum(margin,0.),np.arcsinh(disagreement/sigma),
                             np.arcsinh(magnitude/sigma)))
    def combine(a):
        return np.column_stack((a.reshape(len(a),a.shape[1]*a.shape[2]),extra))
    return distance,active[:,0],elapsed,margin,combine(motion),combine(camera)


def train(folder):
    meta,x,ns,truth = data(folder,'fit')
    d,valid,_,_,motion,camera = banks(x)
    group = np.array(CASES)[owners(ns)//3%len(CASES)]
    fit = valid & np.isin(group,MODES['wide'])
    good = ((meta[:,META.index('early')]==0.) & (meta[:,META.index('verified')]>0.)
            & (truth*d>0.) & (abs(d-truth)<=5.))
    # Two-class density-ratio surrogate. Inaccurate responses on shifted
    # histories are excluded only from this training contrast.
    contrast = fit & (good | (truth==0.))
    return {k:logistic(a[mask],good[mask].astype(float))
            for k,a,mask in (('motion',motion,contrast),('contrast',camera,contrast),
                             ('quality',camera,fit))}


def scores(x,weights):
    d,valid,elapsed,margin,motion,camera = banks(x)
    p = probability(camera,weights['contrast'])
    q = probability(camera,weights['quality'])
    supported = np.all(x[:,:,FEATURES.index('distance')]*d[:,None]>0.,axis=1)
    values = dict(elapsed=elapsed,margin=margin,motion=probability(motion,weights['motion']),
                  contrast=p,quality=q,balance=p*q,consensus=np.where(supported,p,-np.inf))
    return d,{k:np.where(valid,v,-np.inf) for k,v in values.items()}


def validate(spec):
    if (spec['version']!=1 or spec['features']!=list(FEATURES)
            or spec['policies']!=list(POLICIES) or spec['target']!=ALPHA):
        raise ValueError('incompatible contrast model')
    for method,n in (('motion',40),('contrast',61),('quality',61)):
        w = spec['weights'][method]
        for field in ('mean','sd','coef'):
            v = np.asarray(w[field],float)
            if v.shape!=(n,) or not np.isfinite(v).all() or (field=='sd' and np.any(v<=0.)):
                raise ValueError('invalid coefficients')
        if not np.isfinite(float(w['intercept'])):
            raise ValueError('invalid intercept')
    if not np.isfinite([spec['cuts'][k] for k in METHODS]).all():
        raise ValueError('invalid threshold')
    return spec


def build(folder):
    weights = train(folder)
    _,x,ns,_ = data(folder,'cal')
    _,values = scores(x,weights)
    cuts = {k:thresholds(v,ns)['wide'] for k,v in values.items()}
    return validate(dict(version=1,features=list(FEATURES),policies=list(POLICIES),
                         target=ALPHA,weights=weights,cuts=cuts))


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec
