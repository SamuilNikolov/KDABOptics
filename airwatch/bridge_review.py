"""Predict the original first-alert amount and validity at three later deadlines."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_delay as delay
from . import bridge_follow as follow

MODEL = delay.MODEL.with_name('bridge_review.json')
ABLATIONS = ('frozen','schedule','motion','optical','fused')
WIDTH = delay.screen.WIDTH+1+3*follow.WIDTH


def design(f,view,method):
    """Pad masked columns so optimizer, dimensions and initialization stay fixed."""
    if method not in ABLATIONS:
        raise ValueError('unknown review method')
    x = np.zeros((len(f['x']),WIDTH))
    x[:,:delay.screen.WIDTH] = f['design'][:,:delay.screen.WIDTH]
    if method=='frozen':
        return x
    z = follow.predictors(view,'fused')
    exposed = np.zeros(follow.WIDTH,bool)
    exposed[0] = True
    if method in ('motion','fused'):
        exposed[:len(follow.MOTION)] = True
    if method in ('optical','fused'):
        exposed[[len(follow.MOTION),len(follow.MOTION)+1,-3,-2]] = True
    if method=='fused':
        exposed[:] = True
    mask = np.r_[True,np.tile(exposed,3)]
    x[:,delay.screen.WIDTH:] = z*mask
    return x


def views(ds,f):
    # Only differences of release times can be used to decide which rows are available.
    meta,rows,_,ns = ds
    for horizon in follow.HORIZONS:
        yield str(horizon),follow.revisit(rows,meta[:,0],ns,f['end'],f['index'],horizon)


def train(f,t,view):
    active = view['count']>0
    y = np.where(t['verified'],t['y'],0.)[active]
    ok = y< -10.
    out = {}
    for key in ABLATIONS:
        x = design(f,view,key)[active]
        out[key] = dict(net=delay.screen.train(x,ok,-y),
                        reg=delay.base.huber(x,y-f['midpoint'][active]))
    return out


def predict(f,view,method,w,prior):
    """No new observations means no changed scores or estimates."""
    active = view['count']>0
    z = design(f,view,method)[active]
    scores,points = prior
    score = scores['motion'].copy()
    amount = points['motion'].copy()
    linear = points['huber'].copy()
    s,a = delay.screen.infer(z,w['net'])
    reg = w['reg']
    d = reg['coef'][0]+delay.base.band.standardized(z,reg)@reg['coef'][1:]
    score[active] = s
    amount[active] = a
    linear[active] = f['midpoint'][active]+d
    return score,amount,linear


def calibrate(f,values):
    n = len(f['issued'])//3
    v = np.full(n,-np.inf)
    controls = f['index']%3==0
    v[f['index'][controls]//3] = values[controls]
    return {key:delay.cut(v,*args) for key,args in delay.BUDGETS.items()}


def build(root,baseline):
    detectors = delay.base.detectors()
    ds = delay.study.data(root,'fit')
    f,t = delay.previous.observations(ds,detectors)
    fits = {}
    for key,view in views(ds,f):
        fits[key] = train(f,t,view)
        print(key,int((view['count']>0).sum()),flush=True)
    del ds,f,t
    ds = delay.study.data(root,'cal')
    f,_ = delay.previous.observations(ds,detectors)
    prior = delay.predict(f,baseline['fit'])
    for key,view in views(ds,f):
        for method,w in fits[key].items():
            score,_,_ = predict(f,view,method,w,prior)
            w['cuts'] = calibrate(f,score)
    return dict(version=1,fits=fits)


def validate(spec):
    if spec['version']!=1:
        raise ValueError('wrong review model')
    def check(x,shape):
        if np.shape(x)!=shape or not np.isfinite(x).all():
            raise ValueError('invalid review coefficients')
    h = delay.screen.HIDDEN
    for horizon in follow.HORIZONS:
        for method in ABLATIONS:
            w = spec['fits'][str(horizon)][method]
            for name in ('net','reg'):
                for col in ('center','sd'):
                    check(w[name][col],(WIDTH,))
                if min(w[name]['sd'])<=0.:
                    raise ValueError('invalid scale')
            check(w['reg']['coef'],(WIDTH+1,))
            for param,shape in zip(w['net']['params'],((WIDTH,h),(h,),(h,2),(2,)),strict=True):
                check(param,shape)
            check([w['cuts'][k] for k in delay.BUDGETS],(len(delay.BUDGETS),))
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    baseline = delay.validate(json.loads(delay.MODEL.read_text()))
    spec = validate(build(a.root,baseline))
    with a.out.open('x',encoding='utf8',newline='\n') as file:
        json.dump(spec,file,separators=(',',':'),allow_nan=False)
        file.write('\n')
