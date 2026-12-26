"""Versioned, sign-symmetric policies for revising a camera-supported displacement."""
import json
from pathlib import Path

import numpy as np

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/velocity/gate.json'
FEATURES = ('report','camera','joint','disagreement','common','alignment',
            'camera_precision','camera_evidence','combined_evidence','residual',
            'uncertainty','support','unanimous','relative_step')
POLICIES = ('soft','select','cautious','benefit','shrink')


def features(x):
    # No absolute heading, timestamp, label, paired control or identity. Reversing
    # the sign of the speed and position errors leaves all features unchanged.
    v = np.asarray(x['velocity'],float)
    o = np.asarray(x['optical_mps'],float)
    j = np.asarray(x['joint'],float)
    info = np.maximum(0.,x['information'])
    precision = np.minimum(5.,np.sqrt(info))
    agreement = np.minimum(np.abs(v),np.abs(o))*np.sign(v*o)
    return np.stack((np.minimum(abs(v),4.),np.minimum(abs(o),4.),
                     np.minimum(abs(j),4.),np.minimum(abs(v-o),5.),
                     np.clip(agreement,-3.,3.),np.clip(v*o,-6.,6.),
                     precision,np.minimum(abs(o)*precision,8.),
                     np.minimum(abs(j)*precision,8.),np.minimum(x['scatter'],4.),
                     np.minimum(x['sigma']/5.,3.),np.minimum(x['n']/10.,2.),
                     np.asarray(x['consensus'],float),
                     np.clip(np.sign(x['raw'])*(x['combined']-x['raw'])/5.,-4.,4.)),axis=-1)


def probability(a,model):
    z = np.clip((a-np.asarray(model['mean']))/np.asarray(model['sd']),-4.,4.)
    score = z@np.asarray(model['coef'])+model['intercept']
    return 1./(1.+np.exp(-np.clip(score,-30.,30.)))


def weights(x,spec):
    a = features(x)
    p = probability(a,spec['fault'])
    q = probability(a,spec['benefit'])
    # Do not change a direction or attempt optical correction without
    # camera support. Both the incoming and combined estimates must agree.
    ok = (x['information']>0.) & (x['raw']*x['combined']>0.)
    return {name:np.where(ok,w,0.) for name,w in (
        ('soft',p),('select',p>.5),('cautious',p>spec['threshold']),
        ('benefit',q>.5),('shrink',np.clip(2.*q-.5,0.,1.)))}


def estimates(x,spec):
    delta = x['combined']-x['raw']
    return {k:x['raw']+w*delta for k,w in weights(x,spec).items()}


def load(path=MODEL):
    spec = json.loads(path.read_text(encoding='utf8'))
    if spec['version']!=1 or spec['features']!=list(FEATURES) or not 0.<=spec['threshold']<=1.:
        raise ValueError('unexpected policy schema')
    for name in ('fault','benefit'):
        params = spec[name]
        if not np.isfinite(params['intercept']):
            raise ValueError('invalid intercept')
        for key in ('mean','sd','coef'):
            arr = np.asarray(params[key],float)
            if arr.shape!=(len(FEATURES),) or not np.isfinite(arr).all() or (key=='sd' and (arr<=0).any()):
                raise ValueError('invalid model coefficient')
    return spec
