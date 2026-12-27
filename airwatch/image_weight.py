"""Estimate current displacement with frozen first decisions and bounded sensor weights."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_sparse as sparse

geometry = sparse.geometry
MODEL = geometry.MODEL.with_name('image_weight.json')
TRAIN = ('complete','half','loss','rough','jump')
ESTIMATES = ('original','motion','camera','equal','shared','robust','tolerance')
FEATURES = (*geometry.FEATURES,'previous_signed','difference','current_lever','previous_lever')
FIT_SALT = 880000
TEST_SALT = 888000


def evidence(a,b):
    """Use only observable two-report features, reflecting both signs alike."""
    chosen,direction,x = geometry.features(a,b)
    step = b['motion'][2]
    bearing = a['ray']
    x = np.column_stack((x,direction*geometry.lag(bearing)/30.,
                         direction*(bearing-step)/20.,a['lever'],geometry.lag(a['lever'])))
    return chosen,x,step,bearing


def normalized(x,w):
    z = np.clip((x-w['mean'])/w['sd'],-5.,5.)
    return np.column_stack((np.ones(len(z)),z))


def sigmoid(logit):
    return 1./(1.+np.exp(-np.clip(logit,-35.,35.)))


def fit(x,step,bearing,y):
    """Fit linear log-odds of the camera weight under two smooth distance losses."""
    if (x.shape!=(len(y),len(FEATURES)) or not len(y)
            or not np.isfinite(x).all() or not np.isfinite([step,bearing,y]).all()):
        raise ValueError('invalid training data')
    w = dict(n=len(y),mean=x.mean(0).tolist(),sd=np.maximum(.02,x.std(0)).tolist())
    z = normalized(x,w)
    delta = bearing-step
    # Full-batch Adam. Start with equal weights. The second loss starts at the robust fit.
    beta = np.zeros(z.shape[1])
    for objective in ('robust','tolerance'):
        m = np.zeros_like(beta)
        v = m.copy()
        for i in range(1,161):
            p = sigmoid(z@beta)
            error = step+p*delta-y
            deriv = error/np.hypot(4.,error)
            if objective=='tolerance':
                dist = np.hypot(.25,error)
                miss = sigmoid((dist-5.)/1.25)
                deriv = .1*deriv+4.*miss*(1.-miss)*error/dist
            grad = z.T@(deriv*delta*p*(1.-p))/len(y)+.002*beta
            m = .9*m+.1*grad
            v = .999*v+.001*grad**2
            beta -= .04*(m/(1.-.9**i))/(np.sqrt(v/(1.-.999**i))+1.e-8)
        w[objective] = beta.tolist()
    return w


def train(ds):
    rows = []
    for channel in TRAIN:
        tags = sparse.channel(ds,channel,salt=FIT_SALT)
        for _,_,a,b,labels,y in sparse.comparisons(ds,tags,'bridge'):
            ok,x,step,ray = evidence(a,b)
            selected = ok&labels&geometry.lag(labels)&(np.sign(step)*y>10.)
            rows.append(np.column_stack((x[selected],step[selected],ray[selected],y[selected])))
    data = np.concatenate(rows)
    return fit(data[:,:-3],*data[:,-3:].T)


def validate(spec):
    if spec['version']!=1 or tuple(spec['features'])!=FEATURES or tuple(spec['train'])!=TRAIN:
        raise ValueError('unknown sensor weighting model')
    w = spec['weights']
    if type(w['n']) is not int or w['n']<=0:
        raise ValueError('invalid training count')
    for key in ('mean','sd','robust','tolerance'):
        x = np.asarray(w[key],float)
        if x.shape!=(len(FEATURES)+int(key in ('robust','tolerance')),) or not np.isfinite(x).all():
            raise ValueError('invalid coefficients')
        if key=='sd' and (x<=0.).any():
            raise ValueError('invalid scale')
    return spec


def estimates(a,b,w):
    ok,x,step,ray = evidence(a,b)
    z = normalized(x[ok],w)
    # Approximate common variance from the current tag. Retain both noise floors.
    common = (a['speed']*geometry.SIGMA)**2
    motion = np.maximum(1.,a['step_scale']**2-common)
    optical = np.maximum(1.,a['scale']**2-common)
    out = dict(original=b['agreement'][2],motion=step,camera=ray,equal=.5*(step+ray),
               shared=step+(ray-step)*motion/(motion+optical))
    for method in ('robust','tolerance'):
        p = sigmoid(z@w[method])
        v = out['original'].copy()
        v[ok] = (1.-p)*step[ok]+p*ray[ok]
        out[method] = v
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh path')
    w = train(sparse.epoch.study.data(a.root,'fit'))
    spec = validate(dict(version=1,features=FEATURES,train=TRAIN,weights=w))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
    print(w['n'])
