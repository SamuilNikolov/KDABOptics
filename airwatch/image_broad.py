"""Test whether a broader clock range calls for retraining or only a new cutoff."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import image_jump as prior

base = prior.base
MODEL = prior.MODEL.with_name('image_broad.json')
SALT = 898000
PROTECT = prior.CHANNELS
CHANNELS = (*PROTECT,'outside','return')
METHODS = ('source','recalibrated','old_distance','margin','direction','distance')
RADIUS = 1.65


def fixture(ds,channel,salt):
    if channel in PROTECT:
        return prior.fixture(ds,channel,salt)
    if channel not in CHANNELS:
        raise ValueError('unknown transfer challenge')
    raw,swapped,u = base.simulate(ds,'mix05',salt)
    n = len(ds[1])
    rng = np.random.default_rng(salt+371001)
    start = rng.uniform(2.,12.,n)
    magnitude = rng.uniform(.2,.9,n)+(.75 if channel=='return' else 1.5)
    magnitude *= rng.choice([-1.,1.],n)
    idx = np.repeat(np.arange(n),ds[1])
    t = ds[3][:,0]-start[idx]
    active = (t>=0.)&((t<3.)|(channel=='outside'))
    raw = raw+np.round(100.*active*magnitude[idx])/100.
    tags,reject,meta = base.filter_source(raw,swapped,u,'s99')
    return tags,raw,reject,meta


def signature():
    return sha256(prior.MODEL.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def source_model():
    return prior.validate(json.loads(prior.MODEL.read_text()))


def screens(a,b,inputs,models,old,w):
    use,d,x,_ = prior.design(a,b,inputs)
    point = base.band.weight.estimates(a,b,models[0]['weights'])['robust']
    first = prior.network_scores(use,d,x,old['weights'])
    updated = prior.network_scores(use,d,x,w)
    mean = .5*(a['speed']+base.geometry.lag(a['speed']))
    motion = (abs(b['motion'][2])-10.-RADIUS*mean)/a['step_scale']
    optical = (d*a['ray']-10.-RADIUS*a['speed'])/a['scale']
    scores = dict(source=first['direction'],recalibrated=first['direction'],
                  old_distance=first['distance'],margin=d*np.maximum(0.,np.minimum(motion,optical)),
                  direction=updated['direction'],distance=updated['distance'])
    return {k:(use,v,point) for k,v in scores.items()}


def decisions(ds,tags,spec,models,old):
    return prior.decisions(ds,tags,spec,models,old,methods=METHODS,score=screens)


def train(root):
    models = base.band.load_models()
    old = source_model()
    w = prior.fit(base.sparse.epoch.study.data(root,'fit'),models,PROTECT)
    ds = base.sparse.epoch.study.data(root,'cal')
    n = len(ds[1])
    peaks = {m:np.zeros(n) for m in METHODS}
    for channel in PROTECT:
        tags = fixture(ds,channel,881000)[0]
        idx,_,a,b,x,_,_ = next(base.batches(ds,tags))
        for key,(use,z,_) in screens(a,b,x,models,old,w).items():
            np.maximum.at(peaks[key],idx,np.where(use,abs(z),0.))
    cuts = {}
    for key,v in peaks.items():
        cut = old['cuts']['direction']['cut'] if key=='source' else float(np.sort(v)[::-1][int(n*.001)])
        cuts[key] = dict(cut=cut,count=int((v>cut).sum()))
    return validate(dict(version=1,source=signature(),features=prior.FEATURES,conditions=PROTECT,
                         radius=RADIUS,n=n,weights=w,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or spec['source']!=signature() or tuple(spec['features'])!=prior.FEATURES
            or tuple(spec['conditions'])!=PROTECT or spec['n']!=8064 or spec['radius']!=RADIUS):
        raise ValueError('incompatible training range')
    prior.validate_weights(spec['weights'])
    for key in METHODS:
        v = spec['cuts'][key]
        limit = spec['n'] if key=='source' else 8
        if (not np.isfinite(v['cut']) or v['cut']<0. or type(v['count']) is not int
                or not 0<=v['count']<=limit):
            raise ValueError('bad calibration')
    if spec['cuts']['source']['cut']!=source_model()['cuts']['direction']['cut']:
        raise ValueError('changed reference threshold')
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
