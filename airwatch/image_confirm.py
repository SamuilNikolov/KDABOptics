"""Confirm a first camera alert at the next report with a measurement timestamp."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_timing as timing

MODEL = timing.MODEL.with_name('image_confirm.json')
band = timing.band
SALT = 894000
MAX_WAIT = 3.5
MIN_ADVANCE = .15
EXTRA = ('wait','advance','next_age','next_delay','next_ray','next_z','next_step',
         'next_motion_z','displacement_change','reversal','relative_change','next_lever')
FEATURES = (*timing.FEATURES,*EXTRA)
METHODS = ('linear','network','accurate')


def later(a,b,row,tags,previous,current,point):
    """Return follow-up features only if the immediately following tagged fix qualifies."""
    dt = row[current,0]-row[previous,0]
    advance = tags[current]-tags[previous]
    valid = (b['motion'][0][current]&(dt>0.)&(dt<=MAX_WAIT)&(advance>=MIN_ADVANCE))
    direction = np.sign(point)
    ray = direction*a['ray'][current]
    step = direction*b['motion'][2][current]
    delta = ray-abs(point)
    z = np.column_stack((dt,advance,row[current,1]-tags[current],row[current,0]-row[current,1],
                         ray/40.,ray/a['scale'][current],step/40.,step/a['step_scale'][current],
                         delta/40.,step/np.maximum(10.,abs(point)),
                         abs(delta)/np.maximum(10.,abs(point)),a['lever'][current]))
    return valid,z


def collect(ds,tags,models):
    """Freeze the original position, signed distance, release and track evidence."""
    spec,detector = models
    n = len(ds[1])
    keep,sample,_ = band.sparse.select(ds[1],ds[3][:,0],ds[3][:,1],tags,'bridge')
    if not len(sample):
        keep = np.ones(len(ds[3]),bool)
        sample = np.zeros(len(keep))
    row = ds[3][keep,:2]
    arms = []
    for idx,t,a,b,labels,y in band.sparse.comparisons(ds,tags,'bridge'):
        valid,z,_ = band.weight.geometry.screens(a,b,detector['weights'])['logistic']
        point = band.weight.estimates(a,b,spec['weights'])['robust']
        cut = detector['cuts']['logistic']['protected']
        result = band.sparse.report.first(n,idx,(valid,z,point),labels,y,'logistic',cut,t)
        hits = np.flatnonzero(valid&(abs(z)>cut))
        chosen = np.full(n,len(idx),int)
        np.minimum.at(chosen,idx[hits],hits)
        start = np.where(result['issued'],chosen,0)
        nxt = np.minimum(start+1,len(idx)-1)
        old = timing.features(band.features(a,b,point),timing.evidence(a,b,point,row,sample))
        x = np.where(result['issued'][:,None],old[start],0.)
        ok,extra = later(a,b,row,sample,start,nxt,result['point'])
        ok &= result['issued']&(idx[nxt]==idx[start])
        result.update(x=x,available=ok,next_verified=ok&labels[nxt],
                      extra=np.where(ok[:,None],extra,0.),wait=np.where(ok,t[nxt]-t[start],0.))
        arms.append(result)
    return arms


def joint(a):
    return np.column_stack((a['x'],a['extra']))


def fit(ds,models):
    rows = []
    for name in timing.TRAIN:
        tags = timing.sample(ds,name,880000)
        for a in collect(ds,tags,models):
            ok = a['available']
            correct = a['verified']&a['next_verified']&(np.sign(a['point'])*a['truth']>10.)
            accurate = correct&(abs(a['point']-a['truth'])<=10.)
            rows.append(np.column_stack((joint(a)[ok],correct[ok],accurate[ok])))
    data = np.concatenate(rows)
    x,y = data[:,:-2],data[:,-2:]
    w = timing.defense.fit(x,y[:,0],width=len(FEATURES))
    net = timing.network(band.weight.normalized(x,w)[:,1:],y)
    return dict(linear=w,net=net)


def scores(x,w):
    z = band.weight.normalized(x,w['linear'])
    a,b,c,d = (np.asarray(v) for v in w['net'])
    logits = np.tanh(z[:,1:]@a+b)@c+d
    return dict(linear=z@w['linear']['beta'],network=logits[:,0],accurate=logits[:,1])


def immediate(x,spec):
    w = spec['weights']
    z = band.weight.normalized(x,w['linear'])
    a,b,c,d = (np.asarray(v) for v in w['net'])
    return (np.tanh(z[:,1:]@a+b)@c+d)[:,0]


def calibrate(ds,models,w):
    peaks = {key:np.full(len(ds[1]),-np.inf) for key in METHODS}
    for name in timing.TRAIN:
        tags = timing.sample(ds,name,881000)
        a = collect(ds,tags,models)[0]
        ok = a['available']
        for key,v in scores(joint(a),w).items():
            peaks[key][ok] = np.maximum(peaks[key][ok],v[ok])
    return {key:{k:float(np.sort(v)[::-1][int(len(v)*p)]) for k,p in timing.defense.BUDGETS.items()}
            for key,v in peaks.items()}


def train(root):
    models = band.load_models()
    w = fit(band.sparse.epoch.study.data(root,'fit'),models)
    cuts = calibrate(band.sparse.epoch.study.data(root,'cal'),models,w)
    return validate(dict(version=1,models=band.signatures(),features=FEATURES,weights=w,cuts=cuts,
                         max_wait=MAX_WAIT,min_advance=MIN_ADVANCE,conditions=timing.TRAIN))


def validate(spec):
    if (spec['version']!=1 or spec['models']!=band.signatures() or tuple(spec['features'])!=FEATURES
            or tuple(spec['conditions'])!=timing.TRAIN or spec['max_wait']!=MAX_WAIT
            or spec['min_advance']!=MIN_ADVANCE):
        raise ValueError('invalid confirmation model')
    w = spec['weights']
    for k in ('beta','mean','sd'):
        v = np.asarray(w['linear'][k])
        if v.shape!=(len(FEATURES)+int(k=='beta'),) or not np.isfinite(v).all() or (k=='sd' and (v<=0.).any()):
            raise ValueError('invalid linear model')
    shapes = [(len(FEATURES),timing.WIDTH),(timing.WIDTH,),(timing.WIDTH,2),(2,)]
    for v,shape in zip(w['net'],shapes,strict=True):
        if np.shape(v)!=shape or not np.isfinite(v).all():
            raise ValueError('bad confirmation network')
    for k in METHODS:
        c = spec['cuts'][k]
        if not np.isfinite([c['wide'],c['strict']]).all() or c['strict']<c['wide']:
            raise ValueError('bad confirmation cutoff')
    return spec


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
    w = spec['weights']['linear']
    print(w['count'],w['negative'],spec['cuts'])
