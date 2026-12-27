"""How much quality information does a 1 Hz camera corroborator need?"""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_proxy as proxy

defense = proxy.defense
band = defense.band
sparse = band.sparse
geometry = band.weight.geometry
MODEL = band.MODEL.with_name('image_quality.json')
SALT = 896000
PROTECT = ('clean','mix05','burst','switch')
CHANNELS = (*PROTECT,'mix20','reset','both')
SENSITIVITY = dict(blind=None,discard=0.,s90=.9,s99=.99,s999=.999,perfect=1.)
METHODS = ('agreement','geometry','quality')
FEATURES = (*geometry.FEATURES,'direction','age','old_age','age_change','delivery',
            'old_delivery','api_spacing','tag_spacing','current_fresh','previous_fresh',
            'signed_age_change','signed_age','speed_change_signed','current_lever','old_lever')


def simulate(ds,channel,salt):
    """Test-only generation. Clock steps affect times independently of source labels."""
    if channel not in CHANNELS:
        raise ValueError('unknown quality challenge')
    base = dict(reset='clean',both='mix05').get(channel,channel)
    tags,swapped,_ = proxy.simulate(ds,base,salt=salt)
    if channel in ('reset','both'):
        tags = tags+2.*ds[3][:,13]
    u = np.random.default_rng(salt+82231).random(len(tags))
    return tags,swapped,u


def filter_source(raw,swapped,u,level):
    rate = SENSITIVITY[level]
    mask = np.isfinite(raw)
    reject = (np.zeros(len(raw),bool) if rate is None
              else u<np.where(swapped,rate,0. if level=='perfect' else .01))
    allowed = mask&~reject
    meta = dict(tags=int(mask.sum()),substitutions=int((mask&swapped).sum()),
                rejected_good=int((mask&reject&~swapped).sum()),
                missed=int((allowed&swapped).sum()),retained=int(allowed.sum()))
    return np.where(allowed,raw,np.nan),reject,meta


def features(a,b,row,tags):
    eligible,d,x = geometry.features(a,b)
    lag = geometry.lag
    age = row[:,1]-tags
    delta = age-lag(age)
    delivery = row[:,0]-row[:,1]
    fresh = np.exp(-.5*(age/.12)**2)
    f = np.column_stack((x,d,age,lag(age),delta,delivery,lag(delivery),
                         row[:,1]-lag(row[:,1]),tags-lag(tags),fresh,lag(fresh),
                         d*delta,d*age,d*(a['speed']-lag(a['speed']))/5.,
                         a['lever'],lag(a['lever'])))
    return eligible,d,f


def batches(ds,tags):
    r = ds[3]
    keep,sample,_ = sparse.select(ds[1],r[:,0],r[:,1],tags,'bridge')
    if not len(sample):
        keep = np.ones(len(tags),bool)
        sample = np.zeros(len(tags))
    row = r[keep,:2]
    for idx,t,a,b,labels,y in sparse.comparisons(ds,tags,'bridge'):
        yield idx,t,a,b,features(a,b,row,sample),labels,y


def fit(ds,models):
    examples = []
    for c in PROTECT:
        tags = simulate(ds,c,880000)[0]
        for _,_,a,b,(use,d,x),labels,y in batches(ds,tags):
            point = band.weight.estimates(a,b,models[0]['weights'])['robust']
            yes = labels&geometry.lag(labels)&(d*y>10.)&(abs(point-y)<=5.)
            examples.append(np.column_stack((x[use],yes[use])))
    data = np.concatenate(examples)
    return defense.fit(data[:,:-1],data[:,-1],width=len(FEATURES))


def screens(a,b,inputs,models,weights):
    use,d,x = inputs
    point = band.weight.estimates(a,b,models[0]['weights'])['robust']
    score = np.zeros(len(use))
    z = band.weight.normalized(x[use],weights)
    score[use] = d[use]*np.logaddexp(0.,z@weights['beta'])
    old = geometry.screens(a,b,models[1]['weights'])['logistic'][1]
    return {key:(use,v,point) for key,v in (
        ('agreement',b['agreement'][1]),('geometry',old),('quality',score))}


def calibrate(ds,models,w):
    n = len(ds[1])
    peaks = {level:{m:np.zeros(n) for m in METHODS} for level in SENSITIVITY}
    for c in PROTECT:
        fixture = simulate(ds,c,881000)
        for level in peaks:
            tags = filter_source(*fixture,level)[0]
            idx,_,a,b,x,_,_ = next(batches(ds,tags))
            for key,(use,z,_) in screens(a,b,x,models,w).items():
                np.maximum.at(peaks[level][key],idx,np.where(use,abs(z),0.))
    def bound(v):
        cut = float(np.sort(v)[::-1][int(n*.001)])
        return dict(cut=cut,count=int((v>cut).sum()))
    return {level:{k:bound(v) for k,v in values.items()} for level,values in peaks.items()}


def train(root):
    models = band.load_models()
    w = fit(sparse.epoch.study.data(root,'fit'),models)
    ds = sparse.epoch.study.data(root,'cal')
    cuts = calibrate(ds,models,w)
    return validate(dict(version=1,models=band.signatures(),features=FEATURES,conditions=PROTECT,
                         sensitivity=SENSITIVITY,n=len(ds[1]),weights=w,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or spec['models']!=band.signatures() or tuple(spec['features'])!=FEATURES
            or tuple(spec['conditions'])!=PROTECT or spec['sensitivity']!=SENSITIVITY or spec['n']!=8064):
        raise ValueError('incompatible quality model')
    for key in ('beta','sd','mean'):
        v = np.asarray(spec['weights'][key])
        if v.shape!=(len(FEATURES)+int(key=='beta'),) or not np.isfinite(v).all() or (key=='sd' and (v<=0.).any()):
            raise ValueError('bad quality weights')
    for level in SENSITIVITY:
        for key in METHODS:
            v = spec['cuts'][level][key]
            if (not np.isfinite(v['cut']) or v['cut']<0. or type(v['count']) is not int
                    or not 0<=v['count']<=8):
                raise ValueError('bad quality calibration')
    return spec


def decisions(ds,tags,spec,models,levels):
    arms = {(level,m):[] for level in levels for m in METHODS}
    for idx,t,a,b,x,labels,y in batches(ds,tags):
        choices = screens(a,b,x,models,spec['weights'])
        for (level,m),rows in arms.items():
            cut = spec['cuts'][level][m]['cut']
            rows.append(sparse.report.first(len(ds[1]),idx,choices[m],labels,y,m,cut,t))
    return arms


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
    w = spec['weights']
    print(w['count'],w['negative'],spec['cuts'])
