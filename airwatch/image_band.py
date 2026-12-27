"""Empirical distance intervals at first camera-corroborated alerts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import image_weight as weight

sparse = weight.sparse
MODEL = weight.MODEL.with_name('image_band.json')
SOURCES = ('complete','half','loss','rough','jump')
SCALES = ('fixed','disagreement','learned')
TARGET = .90
FEATURES = (*weight.FEATURES,'distance','log_disagreement','log_prior','log_scale')


def load_models():
    return (weight.validate(json.loads(weight.MODEL.read_text())),
            weight.geometry.validate(json.loads(weight.geometry.MODEL.read_text())))


def signatures():
    return [sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
            for p in (weight.MODEL,weight.geometry.MODEL)]


def features(a,b,point):
    _,x,step,ray = weight.evidence(a,b)
    prior = weight.geometry.lag(ray)
    return np.column_stack((x,abs(point)/50.,np.log1p(abs(step-ray)),
                            np.log1p(abs(prior)),np.log(a['step_scale'])))


def first(ds,tags,models,*,additional=None):
    """One record per episode per arm. Never feed label or time into the interval fit."""
    spec,detector = models
    n = len(ds[1])
    arms = []
    for idx,t,a,b,labels,y in sparse.comparisons(ds,tags,'bridge'):
        valid,z,_ = weight.geometry.screens(a,b,detector['weights'])['logistic']
        point = weight.estimates(a,b,spec['weights'])['robust']
        cut = detector['cuts']['logistic']['protected']
        result = sparse.report.first(n,idx,(valid,z,point),labels,y,'logistic',cut,t)
        hit = np.flatnonzero(valid&(abs(z)>cut))
        chosen = np.full(n,len(idx),int)
        np.minimum.at(chosen,idx[hit],hit)
        x = features(a,b,point)
        result['x'] = np.vstack((x,np.zeros(len(FEATURES))))[chosen]
        if additional is not None:
            info = additional(a,b,point)
            result['evidence'] = np.vstack((info,np.zeros(info.shape[1])))[chosen]
        arms.append(result)
    return arms


def pool(ds,models,salt):
    for name in SOURCES:
        calls = first(ds,sparse.channel(ds,name,salt=salt),models)
        use = np.concatenate([a['issued'] for a in calls])
        def take(key):
            return np.concatenate([a[key] for a in calls])[use]
        yield name,take('x'),abs(take('point')-take('truth')),take('verified')


def regress(x,error):
    if x.shape!=(len(error),len(FEATURES)) or not len(x) or not np.isfinite(x).all():
        raise ValueError('invalid scale data')
    w = dict(mean=x.mean(0).tolist(),sd=np.maximum(x.std(0),.03).tolist(),n=len(x))
    z = weight.normalized(x,w)
    y = np.log1p(error)
    ridge = np.diag([1.e-6]+[64.]*len(FEATURES))
    w['beta'] = np.linalg.solve(z.T@z+ridge,z.T@y).tolist()
    return w


def scale(x,w):
    log_size = weight.normalized(x,w)@w['beta']
    return dict(fixed=np.ones(len(x)),disagreement=1.+x[:,-3]/3.,
                learned=np.exp(np.clip(log_size,0.,4.)))


def radius(score):
    """Upper empirical order statistic. Unverified calls have infinite nonconformity."""
    if not len(score) or np.isnan(score).any() or (score<0.).any():
        raise ValueError('invalid calibration scores')
    k = int(np.ceil(TARGET*(len(score)+1)))
    if k>len(score) or not np.isfinite(np.partition(score,k-1)[k-1]):
        raise ValueError('insufficient verified calibration calls')
    return float(np.partition(score,k-1)[k-1])


def train(root):
    models = load_models()
    data = list(pool(sparse.epoch.study.data(root,'fit'),models,weight.FIT_SALT))
    w = regress(np.concatenate([x[v] for _,x,_,v in data]),
                np.concatenate([error[v] for _,_,error,v in data]))
    cuts,counts = {},{}
    for name,x,error,v in pool(sparse.epoch.study.data(root,'cal'),models,881000):
        cuts[name] = {key:radius(np.where(v,error/s,np.inf)) for key,s in scale(x,w).items()}
        counts[name] = len(x)
    return validate(dict(version=1,models=signatures(),features=FEATURES,target=TARGET,
                         weights=w,cuts=cuts,counts=counts))


def validate(spec):
    if (spec['version']!=1 or spec['models']!=signatures() or spec['target']!=TARGET
            or tuple(spec['features'])!=FEATURES):
        raise ValueError('interval model mismatch')
    w = spec['weights']
    for key in ('mean','sd','beta'):
        x = np.asarray(w[key],float)
        if x.shape!=(len(FEATURES)+int(key=='beta'),) or not np.isfinite(x).all():
            raise ValueError('invalid interval model')
        if key=='sd' and (x<=0.).any():
            raise ValueError('invalid model scale')
    for name in SOURCES:
        for key in SCALES:
            value = spec['cuts'][name][key]
            if not np.isfinite(value) or value<=0.:
                raise ValueError('invalid empirical quantile')
    return spec


def bands(x,spec):
    for key,s in scale(x,spec['weights']).items():
        for policy,sources in [('normal',('complete','half','loss')),('stress',SOURCES)]:
            yield key,policy,s*max(spec['cuts'][name][key] for name in sources)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh path')
    spec = train(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
    print(spec['weights']['n'],spec['counts'],spec['cuts'])
