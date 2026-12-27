"""Control-calibrated tests of whether the first alert survives clock uncertainty."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_guard as guard
from . import image_geometry_trials as repeat

band = guard.band
MODEL = band.MODEL.with_name('image_defense.json')
TRAIN = ('complete','half','rough','jump','reset','noisy_reset','offset','ramp')
METHODS = ('point','step','scaled','joint','learned','hybrid')
BUDGETS = dict(strict=.001,wide=.005)
PANELS = dict(external=881000,local=890000)
SALT = 891000
FEATURES = (*band.FEATURES,'step_clear','camera_clear','point_clear','motion_z','joint_z')


def candidate(ds,name,models,salt):
    data,tags = guard.sample(ds,name,salt=salt)
    return band.first(data,tags,models,additional=guard.evidence)


def features(x,evidence):
    step,ray,point,speed,current,sigma = evidence.T
    motion = abs(step)-10.-.6*speed
    camera = abs(ray)-10.-.6*current
    distance = abs(point)-10.-.6*current
    # Replace the two nominal time variances with 100 ms jitter for this screen.
    extra = max(0.,.1**2-band.weight.geometry.SIGMA**2)
    scaled = motion/np.sqrt(np.maximum(1.,sigma**2+2.*extra*speed**2))
    ray_scale = np.sqrt(np.maximum(1.,(25.*x[:,band.FEATURES.index('scale')])**2+extra*current**2))
    joint = np.minimum(scaled,camera/ray_scale)
    return np.column_stack((x,motion/30.,camera/30.,distance/30.,scaled,joint))


def examples(ds,models):
    rows = []
    for name in TRAIN:
        for a in candidate(ds,name,models,880000):
            valid = a['verified']&(np.sign(a['point'])*a['truth']>10.)
            use = a['issued']
            x = features(a['x'][use],a['evidence'][use])
            rows.append(np.column_stack((x,valid[use])))
    data = np.concatenate(rows)
    return data[:,:-1],data[:,-1]


def fit(x,y,*,width=len(FEATURES)):
    if (x.shape!=(len(y),width) or width<=0 or not np.isfinite(x).all()
            or not np.array_equal(np.unique(y),[0.,1.])):
        raise ValueError('bad direction training data')
    w = dict(mean=x.mean(0).tolist(),sd=np.maximum(x.std(0),.05).tolist(),
             count=len(y),negative=int((y==0.).sum()))
    z = band.weight.normalized(x,w)
    beta = np.zeros(z.shape[1])
    ridge = np.diag([1.e-6]+[24.]*width)
    for _ in range(30):
        p = band.weight.sigmoid(z@beta)
        h = z.T@(z*(p*(1.-p))[:,None])+ridge
        change = np.linalg.solve(h,z.T@(p-y)+ridge@beta)
        beta -= change
        if np.max(abs(change))<1.e-8:
            break
    return dict(w,beta=beta.tolist())


def scores(x,evidence,w):
    f = features(x,evidence)
    learned = band.weight.normalized(f,w)@w['beta']
    motion,_,point,scaled,joint = f[:,-5:].T
    return dict(point=30.*point,step=30.*motion,scaled=scaled,joint=joint,
                learned=learned,hybrid=scaled+.25*learned)


def calibrate(ds,models,w,salt):
    """Worst score per negative history across all calibration conditions."""
    peaks = {method:np.full(len(ds[1]),-np.inf) for method in METHODS}
    for name in TRAIN:
        control = candidate(ds,name,models,salt)[0]
        use = control['issued']
        for key,value in scores(control['x'],control['evidence'],w).items():
            peaks[key][use] = np.maximum(peaks[key][use],value[use])
    cuts = {}
    for method,v in peaks.items():
        ordered = np.sort(v)[::-1]
        cuts[method] = {name:float(ordered[int(len(v)*budget)]) for name,budget in BUDGETS.items()}
    return cuts


def train(root):
    models = band.load_models()
    w = fit(*examples(band.sparse.epoch.study.data(root,'fit'),models))
    external = band.sparse.epoch.study.data(root,'cal')
    local = repeat.data(root,name=repeat.GUARD)
    cuts = {name:calibrate(ds,models,w,PANELS[name]) for name,ds in
            [('external',external),('local',local)]}
    return validate(dict(version=1,features=FEATURES,models=band.signatures(),conditions=TRAIN,
                         weights=w,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or spec['models']!=band.signatures() or tuple(spec['features'])!=FEATURES
            or tuple(spec['conditions'])!=TRAIN):
        raise ValueError('incompatible clock defense')
    w = spec['weights']
    for key in ('mean','sd','beta'):
        v = np.asarray(w[key],float)
        if v.shape!=(len(FEATURES)+int(key=='beta'),) or not np.isfinite(v).all():
            raise ValueError('invalid coefficients')
        if key=='sd' and (v<=0.).any():
            raise ValueError('invalid scale')
    for name in PANELS:
        for method in METHODS:
            v = spec['cuts'][name][method]
            if not np.isfinite([v['strict'],v['wide']]).all() or v['wide']>v['strict']:
                raise ValueError('insufficient controls or invalid cut')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose fresh path')
    spec = train(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
    print(spec['weights']['count'],spec['weights']['negative'],spec['cuts'])
