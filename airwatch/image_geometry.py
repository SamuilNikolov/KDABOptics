"""Compare geometry gates and signed two-report evidence under uncertain clocks."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch as epoch

MODEL = epoch.MODEL.with_name('image_geometry.json')
GATES = dict(g15=.15,g12=.12,g10=.10,g08=.08,g06=.06)
FLOOR = min(GATES.values())
SIGMA = epoch.measurement(np.empty((0,19)),'ms50')[1]
METHODS = (*GATES,'kinematic','strict','coherent','logistic','robust')
TRAIN = ('ms50','ms100','jump')
PROTECT = ('ms50','ms100','jump','bias','coarse','loss')
CLOCKS = (*PROTECT,'ms20','ms200','api')
POLICIES = ('nominal','protected')
FEATURES = ('step','bearing','step_scaled','bearing_scaled','previous_scaled',
            'innovation','disagreement','previous_error','scale','motion_scale',
            'relative_error','direction_change','speed_change','equivalent_seconds')


def lag(a):
    return np.r_[a[:1],a[:-1]]


def features(a,screens):
    """No clip time, identifier, pixel location, airframe label or absolute position."""
    valid,signed,_ = screens['agreement']
    step = screens['motion'][2]
    direction = np.sign(step)
    scale = a['scale']
    along = direction*a['ray']
    old = direction*lag(a['ray'])
    motion = abs(step)
    z = (along-old)/np.hypot(scale,lag(scale))
    turn = epoch.norm(a['unit']-np.vstack((a['unit'][:1],a['unit'][:-1])))
    x = np.column_stack((
        motion/40.,along/40.,motion/a['step_scale'],along/scale,old/lag(scale),
        z,abs(along-motion)/scale,abs(old)/lag(scale),scale/30.,a['step_scale']/8.,
        abs(along-motion)/np.maximum(motion,10.),turn*20.,
        abs(a['speed']-lag(a['speed']))/5.,motion/np.maximum(a['speed'],8.)))
    return valid&(signed!=0.),direction,x


def design(x,weights):
    z = np.clip((x-weights['mean'])/weights['sd'],-6.,6.)
    return np.column_stack((np.ones(len(z)),z))


def train(ds):
    """Logistic direction check and a robust correction to the integrated velocity residual."""
    examples = []
    for source in TRAIN:
        for _,a,b,ok,y in epoch.batch(ds,source,assumed=SIGMA,floor=FLOOR):
            use,direction,x = features(a,b)
            target = np.where(ok&lag(ok),direction*y,0.)
            examples.append(np.column_stack((x[use],target[use],abs(b['motion'][2][use]))))
    samples = np.concatenate(examples)
    x,target,step = samples[:,:-2],samples[:,-2],samples[:,-1]
    yes = target>10.
    if not 0<yes.sum()<len(yes):
        raise ValueError('need positive and negative examples')
    weights = dict(mean=x.mean(0).tolist(),sd=np.maximum(.05,x.std(0)).tolist(),
                   examples=len(x),positive=int(yes.sum()))
    z = design(x,weights)
    ridge = np.diag([1.e-6]+[16.]*len(FEATURES))
    beta = np.zeros(z.shape[1])
    for _ in range(24):
        p = 1./(1.+np.exp(-np.clip(z@beta,-35.,35.)))
        hessian = z.T@(z*(p*(1.-p))[:,None])+ridge
        delta = np.linalg.solve(hessian,z.T@(p-yes)+ridge@beta)
        beta -= delta
        if np.max(abs(delta))<1.e-8:
            break
    good = z[yes]
    correction = (target-step)[yes]
    coef = np.zeros_like(beta)
    for _ in range(24):
        w = 5./np.hypot(5.,correction-good@coef)
        lhs = good.T@(good*w[:,None])+ridge
        coef = np.linalg.solve(lhs,good.T@(w*correction))
    return dict(weights,beta=beta.tolist(),coef=coef.tolist())


def screens(a,b,weights):
    """All decisions require a matched pair. Optical and motion signs must agree."""
    ok,both,blend = b['agreement']
    lever = np.minimum(a['lever'],lag(a['lever']))
    out = {key:(ok&(lever>=gate),both,blend) for key,gate in GATES.items()}
    step = b['motion'][2]
    ray_z = abs(b['ray'][1])
    step_z = abs(b['motion'][1])
    # Require more motion evidence when the viewing direction is nearly radial.
    penalty = np.clip(.18/np.maximum(lever,FLOOR),1.,2.5)
    adaptive = np.sign(both)*np.minimum(ray_z,step_z/penalty)
    out['kinematic'] = ok,adaptive,blend
    out['strict'] = ok,np.where(step_z>2.5,both,0.),blend
    delta = a['ray']-lag(a['ray'])
    strength = np.maximum(0.,np.sign(both)*delta/np.hypot(a['scale'],lag(a['scale'])))
    out['coherent'] = ok,np.sign(both)*np.minimum(abs(both),strength),blend
    chosen,d,x = features(a,b)
    z = design(x[chosen],weights)
    score = np.zeros(len(ok))
    score[chosen] = d[chosen]*np.logaddexp(0.,z@weights['beta'])
    point = np.zeros(len(ok))
    point[chosen] = d[chosen]*np.maximum(0.,abs(step[chosen])+z@weights['coef'])
    out['logistic'] = ok,score,blend
    out['robust'] = ok,score,point
    return out


def batches(ds,source,weights,arms=epoch.SIGNS):
    for idx,a,b,labels,y in epoch.batch(ds,source,arms,assumed=SIGMA,floor=FLOOR):
        yield idx,a,screens(a,b,weights),labels,y


def calibrate(ds,weights):
    """Maximize over the same control histories under each protected clock."""
    maxima = {}
    for source in PROTECT:
        idx,_,choices,_,_ = next(batches(ds,source,weights,(0.,)))
        for method,(ok,score,_) in choices.items():
            per = np.zeros(len(ds[1]))
            np.maximum.at(per,idx,np.where(ok,abs(score),0.))
            if source=='ms50':
                maxima[method] = [per,per.copy()]
            maxima[method][1] = np.maximum(maxima[method][1],per)
    return {name:{policy:epoch.previous.cut(values,1,.001)
                  for policy,values in zip(POLICIES,arrays,strict=True)}
            for name,arrays in maxima.items()}


def validate(spec):
    if spec['version']!=1 or tuple(spec['features'])!=FEATURES:
        raise ValueError('invalid geometry model')
    w = spec['weights']
    for key in ('mean','sd','beta','coef'):
        x = np.asarray(w[key],float)
        if x.shape!=(len(FEATURES)+int(key in ('beta','coef')),) or not np.isfinite(x).all():
            raise ValueError('invalid geometry coefficients')
        if key=='sd' and (x<=0.).any():
            raise ValueError('invalid scale')
    for method in METHODS:
        lo,hi = (spec['cuts'][method][policy] for policy in POLICIES)
        if not 0.<=lo<=hi or not np.isfinite(hi):
            raise ValueError('invalid geometry thresholds')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    weights = train(epoch.study.data(a.root,'fit'))
    cuts = calibrate(epoch.study.data(a.root,'cal'),weights)
    print(weights['examples'],weights['positive'],cuts)
    spec = validate(dict(version=1,features=FEATURES,weights=weights,cuts=cuts))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
