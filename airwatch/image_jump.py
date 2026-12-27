"""Independent clock faults and mixed timestamp sources in 1 Hz optical checks."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import image_quality as base
from . import image_timing as timing

MODEL = base.MODEL.with_name('image_jump.json')
SALT = 897000
PROTECT = (*base.PROTECT,'reset','both','independent','mixed')
CHANNELS = (*PROTECT,'degraded','ramp','rough','large')
METHODS = ('source','recalibrated','margin','logistic','direction','distance')
FEATURES = (*base.FEATURES,'motion_margin','optical_margin','previous_gap','step_time',
            'bearing_time','clock_consistency','previous_consistency')


def fixture(ds,channel,salt):
    """Simulate independent clock faults by delivery time, without using shift onset."""
    if channel not in CHANNELS:
        raise ValueError('unknown timing challenge')
    source = channel if channel in base.CHANNELS else ('clean' if channel=='independent' else 'mix05')
    r = ds[3]
    if channel=='rough':
        r = r.copy()
        r[:,10] *= 2.
        ds = (*ds[:3],r)
    raw,swapped,u = base.simulate(ds,source,salt)
    if channel not in base.CHANNELS:
        rng = np.random.default_rng(salt+371001)
        n = len(ds[1])
        start = rng.uniform(2.,12.,n)
        magnitude = rng.uniform(.2,.9,n)
        if channel=='large':
            magnitude += .75
        magnitude *= rng.choice([-1.,1.],n)
        idx = np.repeat(np.arange(n),ds[1])
        t = r[:,0]-start[idx]
        change = np.clip(t/4.,0.,1.) if channel=='ramp' else t>=0.
        raw = raw+np.round(100.*change*magnitude[idx])/100.
    tags,reject,meta = base.filter_source(raw,swapped,u,'s90' if channel=='degraded' else 's99')
    return tags,raw,reject,meta


def signature():
    return sha256(base.MODEL.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def source_model():
    return base.validate(json.loads(base.MODEL.read_text()))


def design(a,b,inputs):
    use,d,x = inputs
    lag = base.geometry.lag
    motion = abs(b['motion'][2])
    ray = d*a['ray']
    speed = np.maximum(8.,a['speed'])
    mean = .5*(speed+lag(speed))
    z1 = (motion-10.-.9*mean)/a['step_scale']
    z2 = (ray-10.-.9*speed)/a['scale']
    old = lag(a['ray'])
    features = np.column_stack((x,z1,z2,abs(old)/lag(speed),motion/mean,ray/speed,
                                abs(motion/mean-ray/speed),abs((motion-ray)/mean+d*old/lag(speed))))
    return use,d,features,np.maximum(0.,np.minimum(z1,z2))


def fit(ds,models,channels=PROTECT):
    rows = []
    for channel in channels:
        tags = fixture(ds,channel,880000)[0]
        for _,_,a,b,inputs,labels,y in base.batches(ds,tags):
            use,d,x,_ = design(a,b,inputs)
            point = base.band.weight.estimates(a,b,models[0]['weights'])['robust']
            correct = labels&base.geometry.lag(labels)&(d*y>10.)
            accurate = correct&(abs(point-y)<=5.)
            rows.append(np.column_stack((x[use],correct[use],accurate[use])))
    data = np.concatenate(rows)
    x,y = data[:,:-2],data[:,-2:]
    w = base.defense.fit(x,y[:,1],width=len(FEATURES))
    net = timing.network(base.band.weight.normalized(x,w)[:,1:],y)
    return dict(linear=w,net=net)


def screens(a,b,inputs,models,old,w):
    use,d,x,margin = design(a,b,inputs)
    _,original,point = base.screens(a,b,inputs,models,old['weights'])['quality']
    scores = dict(source=original,recalibrated=original,margin=d*margin)
    scores.update(network_scores(use,d,x,w))
    return {k:(use,v,point) for k,v in scores.items()}


def network_scores(use,d,x,w):
    z = base.band.weight.normalized(x[use],w['linear'])
    m,t,n,u = (np.asarray(p) for p in w['net'])
    logits = (np.tanh(z[:,1:]@m+t)@n+u)
    values = dict(logistic=z@w['linear']['beta'],direction=logits[:,0],distance=logits[:,1])
    scores = {}
    for key,v in values.items():
        scores[key] = np.zeros(len(x))
        scores[key][use] = d[use]*np.logaddexp(0.,v)
    return scores


def calibrate(ds,models,old,w):
    n = len(ds[1])
    peaks = {m:np.zeros(n) for m in METHODS}
    for channel in PROTECT:
        tags = fixture(ds,channel,881000)[0]
        idx,_,a,b,x,_,_ = next(base.batches(ds,tags))
        for key,(use,z,_) in screens(a,b,x,models,old,w).items():
            np.maximum.at(peaks[key],idx,np.where(use,abs(z),0.))
    cuts = {}
    for key,v in peaks.items():
        cut = (old['cuts']['s99']['quality']['cut'] if key=='source'
               else float(np.sort(v)[::-1][int(n*.001)]))
        cuts[key] = dict(cut=cut,count=int((v>cut).sum()))
    return cuts


def train(root):
    models = base.band.load_models()
    old = source_model()
    w = fit(base.sparse.epoch.study.data(root,'fit'),models)
    ds = base.sparse.epoch.study.data(root,'cal')
    cuts = calibrate(ds,models,old,w)
    return validate(dict(version=1,source=signature(),features=FEATURES,conditions=PROTECT,
                         n=len(ds[1]),weights=w,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or spec['source']!=signature() or tuple(spec['features'])!=FEATURES
            or tuple(spec['conditions'])!=PROTECT or spec['n']!=8064):
        raise ValueError('incompatible clock model')
    validate_weights(spec['weights'])
    for key in METHODS:
        v = spec['cuts'][key]
        limit = spec['n'] if key=='source' else 8
        if (not np.isfinite(v['cut']) or v['cut']<0. or type(v['count']) is not int
                or not 0<=v['count']<=limit):
            raise ValueError('bad calibration')
    if spec['cuts']['source']['cut']!=source_model()['cuts']['s99']['quality']['cut']:
        raise ValueError('changed original threshold')
    return spec


def validate_weights(w):
    for key in ('beta','sd','mean'):
        v = np.asarray(w['linear'][key])
        if v.shape!=(len(FEATURES)+int(key=='beta'),) or not np.isfinite(v).all() or (key=='sd' and (v<=0.).any()):
            raise ValueError('bad linear coefficients')
    shapes = [(len(FEATURES),timing.WIDTH),(timing.WIDTH,),(timing.WIDTH,2),(2,)]
    for v,shape in zip(w['net'],shapes,strict=True):
        if np.shape(v)!=shape or not np.isfinite(v).all():
            raise ValueError('invalid network')


def decisions(ds,tags,spec,models,old,*,methods=METHODS,score=screens):
    arms = {m:[] for m in methods}
    for idx,t,a,b,x,labels,y in base.batches(ds,tags):
        for key,choice in score(a,b,x,models,old,spec['weights']).items():
            cut = spec['cuts'][key]['cut']
            arms[key].append(base.sparse.report.first(len(ds[1]),idx,choice,labels,y,key,cut,t))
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
    w = spec['weights']['linear']
    print(w['count'],w['negative'],spec['cuts'])
