"""Calibrate backward decisions on long hidden delays at a frozen first candidate."""
import json
from pathlib import Path

import numpy as np

from . import bridge_range as previous
from . import bridge_delay_trials as study
from .speed_gate_train import logistic

base = previous.base
screen = base.screen
MODEL = previous.MODEL.with_name('bridge_delay.json')
BUDGETS = dict(one_per_thousand=(1,.001),five_per_thousand=(1,.005),
               group_one_percent=(9,.01),group_five_percent=(9,.05))
METHODS = ('level','step','both','logistic','compact','motion','joint','upper')


def fit(f,t):
    ok = t['verified']&(t['y']< -10.)
    x = f['design'][:,:screen.WIDTH]
    y = np.where(t['verified'],t['y'],0.)
    return dict(linear=logistic(x,ok),compact=screen.train(f['x'],ok,-y),
                motion=screen.train(x,ok,-y),amount=base.fit(f,t))


def predict(f,w):
    """No truth, clip, sample identifier, timestamps or absolute location are inputs."""
    x = f['design'][:,:screen.WIDTH]
    speed = f['speed']
    if not (np.isfinite(speed)&(speed>0.)).all():
        raise ValueError('invalid speed')
    level = (-f['level']-10.)/speed
    step = (-f['extra'][:,2]-10.)/speed
    motion,point = screen.infer(x,w['motion'])
    compact,short = screen.infer(f['x'],w['compact'])
    both = np.minimum(level,step)
    limits = f['level'][:,None]+speed[:,None]*base.band.quantiles(f['x'],w['amount']['age'])
    amounts,_ = base.estimates(f,w['amount'])
    scores = dict(level=level,step=step,both=both,logistic=screen.regress(x,w['linear']),
                  compact=compact,motion=motion,joint=both+np.log1p(motion),
                  upper=-limits[:,2])
    points = dict(motion=point,compact=short,elapsed=amounts['elapsed'],
                  huber=amounts['huber'],midpoint48=f['level']+2.4*speed)
    return scores,points


def cut(per_control,block,alpha):
    """Take maxima over matched conditions before ranking. Use strict exceedance."""
    values = np.asarray(per_control,float)
    if (values.ndim!=1 or not len(values) or block not in (1,9) or len(values)%block
            or not 0.<alpha<1. or np.isnan(values).any() or np.isposinf(values).any()):
        raise ValueError('invalid control scores')
    v = values.reshape(-1,block).max(1)
    rank = int(np.ceil((len(v)+1)*(1.-alpha)))
    if rank>len(v):
        raise ValueError('too few calibration groups')
    c = float(np.sort(v)[rank-1])
    if not np.isfinite(c):
        raise ValueError('insufficient backward controls for this threshold')
    return c


def calibrate(f,scores):
    """Forward and absent first calls cannot be backward false resolutions."""
    n = len(f['issued'])
    if n%27:
        raise ValueError('missing matched arms or conditions')
    controls = f['index']%3==0
    def limits(z):
        if z.shape!=controls.shape or not np.isfinite(z).all():
            raise ValueError('invalid score')
        v = np.full(n//3,-np.inf)
        v[f['index'][controls]//3] = z[controls]
        return {key:cut(v,*args) for key,args in BUDGETS.items()}
    return {name:limits(scores[name]) for name in METHODS}


def validate(spec):
    if spec['version']!=1:
        raise ValueError('incompatible delay model')
    def check(arr,shape):
        if np.shape(arr)!=shape or not np.isfinite(arr).all():
            raise ValueError('invalid delay coefficients')
    w = spec['fit']
    for key,width,h,out in (('motion',screen.WIDTH,screen.HIDDEN,2),
                            ('compact',base.band.WIDTH,screen.HIDDEN,2),
                            ('age',base.band.WIDTH,base.band.HIDDEN,3)):
        v = w[key] if key!='age' else w['amount']['age']
        for col in ('center','sd'):
            check(v[col],(width,))
        if min(v['sd'])<=0.:
            raise ValueError('invalid scale')
        for a,shape in zip(v['params'],((width,h),(h,),(h,out),(out,)),strict=True):
            check(a,shape)
    for v,mean,width,bias in ((w['linear'],'mean',screen.WIDTH,0),
                              (w['amount']['reg'],'center',base.WIDTH,1)):
        check(v[mean],(width,))
        check(v['sd'],(width,))
        check(v['coef'],(width+bias,))
        if min(v['sd'])<=0.:
            raise ValueError('invalid regression scale')
    check(w['linear']['intercept'],())
    for key in METHODS:
        check([spec['cuts'][key][name] for name in BUDGETS],(len(BUDGETS),))
    return spec


def build(root):
    models = base.detectors()
    w = fit(*previous.observations(study.data(root,'fit'),models))
    f,_ = previous.observations(study.data(root,'cal'),models)
    scores,_ = predict(f,w)
    return validate(dict(version=1,fit=w,cuts=calibrate(f,scores),
                         control_histories=len(f['issued'])//3,
                         control_calls=int((f['index']%3==0).sum())))


if __name__=='__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    spec = build(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as file:
        json.dump(spec,file,allow_nan=False,separators=(',',':'))
        file.write('\n')
    print(spec['fit']['motion']['n'],spec['control_calls'],spec['cuts'])
