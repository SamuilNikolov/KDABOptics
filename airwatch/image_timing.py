"""Screen mixed timestamp sources using local age, geometry and motion at the first alert."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_proxy as proxy

defense = proxy.defense
band = defense.band
MODEL = band.MODEL.with_name('image_timing.json')
SALT = 893000
TRAIN = ('clean','mix05','burst','switch','reset','noisy_reset')
CHANNELS = (*proxy.CHANNELS,'reset','noisy_reset','extreme','ramp')
METHODS = ('motion','age','linear','network','accurate')
EXTRA = ('sign','position_age','prior_age','api_lag','prior_lag','release_gap','tag_gap',
         'young','young_prior','signed_age','reversed','abs_age_delta')
FEATURES = (*defense.FEATURES,*EXTRA)
WIDTH = 20


def sample(ds,name,salt):
    if name in proxy.CHANNELS:
        return proxy.simulate(ds,name,salt=salt)[0]
    return defense.guard.sample(ds,name,salt=salt)[1]


def evidence(a,b,point,row,tags):
    """Only delivered relative times. No raw epochs, actor or clip identifiers."""
    lag = band.weight.geometry.lag
    age = row[:,1]-tags
    delay = row[:,0]-row[:,1]
    delta = tags-lag(tags)
    sign = np.sign(point)
    recent = np.exp(-.5*(age/.12)**2)
    motion = defense.guard.evidence(a,b,point)
    extra = np.column_stack((sign,age,lag(age),delay,lag(delay),row[:,0]-lag(row[:,0]),
                             delta,recent,lag(recent),sign*age,delta<0.,abs(age-lag(age))))
    return np.column_stack((motion,extra))


def candidates(ds,tags,models):
    r = ds[3]
    keep,valid,_ = band.sparse.select(ds[1],r[:,0],r[:,1],tags,'bridge')
    if not len(valid):
        keep = np.ones(len(r),bool)
        valid = np.zeros(len(r))
    def observable(a,b,point):
        return evidence(a,b,point,r[keep,:2],valid)
    return band.first(ds,tags,models,additional=observable)


def features(x,e):
    return np.column_stack((defense.features(x,e[:,:6]),e[:,6:]))


def examples(ds,models):
    rows = []
    for name in TRAIN:
        for a in candidates(ds,sample(ds,name,880000),models):
            ok = a['issued']
            signed = a['verified']&(np.sign(a['point'])*a['truth']>10.)
            accurate = signed&(abs(a['point']-a['truth'])<=10.)
            rows.append(np.column_stack((features(a['x'][ok],a['evidence'][ok]),
                                         signed[ok],accurate[ok])))
    data = np.concatenate(rows)
    return data[:,:-2],data[:,-2:]


def network(x,y):
    """A common hidden layer with direction and within-ten-metre classification heads."""
    n,d = x.shape
    if not n or y.shape!=(n,2) or not np.isfinite(x).all() or not np.isin(y,[0.,1.]).all():
        raise ValueError('bad timing targets')
    rng = np.random.default_rng(93310)
    p = [rng.normal(0.,1./np.sqrt(d),(d,WIDTH)),np.zeros(WIDTH),
         rng.normal(0.,.1,(WIDTH,2)),np.zeros(2)]
    m,v = [[np.zeros_like(a) for a in p] for _ in range(2)]
    tick = 0
    for _ in range(32):
        order = rng.permutation(n)
        for start in range(0,n,512):
            j = order[start:start+512]
            z = x[j]
            h = np.tanh(z@p[0]+p[1])
            g = (band.weight.sigmoid(h@p[2]+p[3])-y[j])/len(j)
            dh = (g@p[2].T)*(1.-h**2)
            tick += 1
            for k,grad in enumerate((z.T@dh,dh.sum(0),h.T@g,g.sum(0))):
                if k in (0,2):
                    grad += .0002*p[k]
                m[k] = .9*m[k]+.1*grad
                v[k] = .999*v[k]+.001*grad**2
                p[k] -= .004*(m[k]/(1.-.9**tick))/(np.sqrt(v[k]/(1.-.999**tick))+1.e-8)
    return [a.tolist() for a in p]


def design(x,method):
    if method=='motion':
        return x[:,:len(defense.FEATURES)]
    if method=='age':
        return x[:,len(defense.FEATURES):]
    return x


def fit(x,y):
    w = {}
    for key in METHODS[:3]:
        inputs = design(x,key)
        w[key] = defense.fit(inputs,y[:,0],width=inputs.shape[1])
    z = band.weight.normalized(x,w['linear'])[:,1:]
    w['net'] = network(z,y)
    return w


def scores(x,e,w):
    f = features(x,e)
    result = {k:band.weight.normalized(design(f,k),w[k])@w[k]['beta'] for k in METHODS[:3]}
    z = band.weight.normalized(f,w['linear'])[:,1:]
    a,b,c,d = (np.asarray(v) for v in w['net'])
    result['network'],result['accurate'] = (np.tanh(z@a+b)@c+d).T
    return result


def calibrate(ds,models,w):
    peaks = {key:np.full(len(ds[1]),-np.inf) for key in METHODS}
    for name in TRAIN:
        control = candidates(ds,sample(ds,name,881000),models)[0]
        ok = control['issued']
        for key,v in scores(control['x'],control['evidence'],w).items():
            peaks[key][ok] = np.maximum(peaks[key][ok],v[ok])
    return {key:{k:float(np.sort(v)[::-1][int(len(v)*p)]) for k,p in defense.BUDGETS.items()}
            for key,v in peaks.items()}


def train(root):
    models = band.load_models()
    w = fit(*examples(band.sparse.epoch.study.data(root,'fit'),models))
    cuts = calibrate(band.sparse.epoch.study.data(root,'cal'),models,w)
    return validate(dict(version=1,features=FEATURES,conditions=TRAIN,models=band.signatures(),
                         weights=w,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or tuple(spec['features'])!=FEATURES or tuple(spec['conditions'])!=TRAIN
            or spec['models']!=band.signatures()):
        raise ValueError('incompatible timing model')
    w = spec['weights']
    for method in METHODS[:3]:
        d = design(np.zeros((1,len(FEATURES))),method).shape[1]
        for key in ('mean','sd','beta'):
            v = np.asarray(w[method][key])
            if v.shape!=(d+int(key=='beta'),) or not np.isfinite(v).all() or (key=='sd' and (v<=0.).any()):
                raise ValueError('invalid timing coefficients')
    shapes = [(len(FEATURES),WIDTH),(WIDTH,),(WIDTH,2),(2,)]
    for v,shape in zip(w['net'],shapes,strict=True):
        if np.shape(v)!=shape or not np.isfinite(v).all():
            raise ValueError('invalid network')
    for key in METHODS:
        c = spec['cuts'][key]
        if not np.isfinite([c['wide'],c['strict']]).all() or c['strict']<c['wide']:
            raise ValueError('invalid timing threshold')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh output')
    spec = train(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
    w = spec['weights']['linear']
    print(w['count'],w['negative'],spec['cuts'])
