"""Three consecutive API fixes and optical associations, without acquisition times."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch as epoch
from .image_geometry import lag

MODEL = epoch.MODEL.with_name('image_triple.json')
NAMES = ('current','history','auxiliary','motion')
METHODS = ('envelope',*NAMES,'consensus')
POLICIES = dict(strict=.001,wide=.005)
HIDDEN = 32
FLOOR = .06
WIDTH = 32
ARM = (1.,-1.)


def features(row,a,b):
    """Local incongruities only. No absolute time, location, class or identity."""
    contact,_,step = b['motion']
    valid = contact&lag(contact)
    v = a['speed']
    axis = a['unit']
    point = row[:,2:5]
    prev = np.maximum(np.arange(len(row))-1,0)
    span = row[:,1]-row[prev,1]
    residual = point-point[prev]-.5*(row[:,5:8]+row[prev,5:8])*span[:,None]
    off = residual-epoch.dot(residual,axis)[:,None]*axis
    turn = axis-axis[prev]
    dv = v-lag(v)
    level = a['ray']+.25*v
    rate = np.maximum(v,8.)
    z = level/a['scale']
    frame = np.column_stack((level/60.,level/rate,z,a['scale']/25.))
    kin = np.column_stack((span,step/60.,step/rate,step/a['step_scale'],dv,
                           dv/np.maximum(span,.25),epoch.norm(turn)*25.,epoch.norm(off)/4.,
                           epoch.dot(off,turn)*20.,epoch.dot(residual,axis)/rate))
    x = np.column_stack((frame,frame[prev],frame[prev[prev]],kin,kin[prev]))
    if x.shape!=(len(row),WIDTH):
        raise ValueError('bad feature layout')
    return valid,x


def arms(ds,signs=epoch.SIGNS):
    """The API time is the only epoch supplied for camera matching."""
    for sign,(idx,a,b,labels,y) in zip(signs,epoch.batch(ds,'api',signs,floor=FLOOR),strict=True):
        row = ds[3][:,:8].copy()
        row[:,2:5] += sign*ds[3][:,16:19]
        ok,x = features(row,a,b)
        # The first-decision evaluator also checks the preceding entry.
        yield idx,ok,x,labels&lag(labels),y


def examples(ds):
    data = []
    age = ds[3][:,1]-ds[3][:,9]
    for _,ok,x,labels,y in arms(ds):
        verified = labels&lag(labels)
        target = np.where(verified,y,0.)
        data.append(np.column_stack((x[ok],target[ok],age[ok])))
    values = np.concatenate(data)
    return values[:,:WIDTH],values[:,-2],values[:,-1]


def normalize(x,w):
    z = np.clip((x-w['mean'])/w['sd'],-6.,6.)
    if w['mode']=='current':
        z[:,8:12] = 0.
        z[:,22:] = 0.
    elif w['mode']=='motion':
        z[:,:12] = 0.
    return z


def hardest(z,params,controls):
    """One strongest non-neutral logit margin per unshifted training episode."""
    idx = np.flatnonzero(controls>=0)
    if not len(idx):
        raise ValueError('need unshifted controls')
    a,b,c,d = params
    logits = np.tanh(z[idx]@a+b)@c+d
    margin = logits[:,1:3].max(1)-logits[:,0]
    group = controls[idx]
    order = np.lexsort((-margin,group))
    return idx[order[np.r_[True,np.diff(group[order])!=0]]]


def fit(ex,mode,*,controls=None):
    """Class logits, two conditional magnitudes and optional auxiliary age head."""
    if mode not in NAMES:
        raise ValueError('unknown triple model')
    x,y,age = ex
    width = x.shape[1]
    if controls is not None and (controls.shape!=y.shape or np.any(y[controls>=0]!=0.)):
        raise ValueError('invalid hard-negative groups')
    w = dict(mode=mode,mean=x.mean(0).tolist(),sd=np.maximum(.05,x.std(0)).tolist(),n=len(x))
    z = normalize(x,w)
    label = (y>10.).astype(int)+2*(y< -10.).astype(int)
    w['counts'] = np.bincount(label,minlength=3).tolist()
    rng = np.random.default_rng(1888)
    p = [rng.normal(0.,1./np.sqrt(width),(width,HIDDEN)),np.zeros(HIDDEN),
         rng.normal(0.,.04,(HIDDEN,6)),np.array([1.,0.,0.,1.,1.,.25])]
    mom,var = [[np.zeros_like(b) for b in p] for _ in range(2)]
    it = 0
    for epoch_id in range(22):
        weight = None
        if controls is not None and epoch_id>=5:
            weight = np.ones(len(x))
            weight[hardest(z,p,controls)] = 5.
        order = rng.permutation(len(x))
        for start in range(0,len(x),1024):
            ids = order[start:start+1024]
            q = label[ids]
            h = np.tanh(z[ids]@p[0]+p[1])
            raw = h@p[2]+p[3]
            g = np.zeros_like(raw)
            v = np.exp(raw[:,:3]-np.max(raw[:,:3],axis=1,keepdims=True))
            g[:,:3] = v/v.sum(1,keepdims=True)
            g[np.arange(len(ids)),q] -= 1.
            if weight is not None:
                g[:,:3] *= weight[ids,None]
            for k in (1,2):
                error = raw[:,k+2]-abs(y[ids])/60.
                g[:,k+2] = .7*(q==k)*error/np.hypot(.12,error)
            if mode=='auxiliary':
                error = raw[:,5]-age[ids]/3.
                g[:,5] = .6*error/np.hypot(.10,error)
            g /= len(ids)
            dh = (g@p[2].T)*(1.-h*h)
            it += 1
            for k,d in enumerate((z[ids].T@dh,dh.sum(0),h.T@g,g.sum(0))):
                if k in (0,2):
                    d += .00015*p[k]
                mom[k] = .9*mom[k]+.1*d
                var[k] = .999*var[k]+.001*d*d
                p[k] -= .003*(mom[k]/(1.-.9**it))/(np.sqrt(var[k]/(1.-.999**it))+1.e-8)
    return dict(w,params=[u.tolist() for u in p])


def infer(x,w):
    z = normalize(x,w)
    a,b,c,d = (np.asarray(v) for v in w['params'])
    raw = np.tanh(z@a+b)@c+d
    # Compete with both other classes. The scores are ranks, not probabilities.
    logits = raw[:,1:3]-np.logaddexp(raw[:,0:1],raw[:,[2,1]])
    return np.logaddexp(0.,logits),np.maximum(0.,raw[:,3:5])*60.


def evidence(x,weights):
    # Elevated forward residuals cannot be explained by more positive age.
    # For backward evidence allow an additional 4.8 seconds at the reported speed.
    direction = np.array(ARM)
    level,elapsed = x[:,0]*60.,x[:,1]
    step,step_s = x[:,13]*60.,x[:,14]
    delay = np.array([0.,4.8])
    inward = np.minimum(elapsed[:,None]*direction,step_s[:,None]*direction)-delay
    scores = dict(envelope=(np.maximum(0.,inward),
                            np.maximum(0.,.5*(level+step)[:,None]*direction)))
    for key in NAMES:
        scores[key] = infer(x,weights[key])
    one,two = scores['history'],scores['auxiliary']
    scores['consensus'] = np.minimum(one[0],two[0]),.5*(one[1]+two[1])
    return scores


def calibrate(ds,weights):
    idx,ok,x,_,_ = next(arms(ds,(0.,)))
    cuts = {}
    for name,(score,_) in evidence(x[ok],weights).items():
        maxima = np.zeros((len(ds[1]),2))
        np.maximum.at(maxima,idx[ok],score)
        cuts[name] = {policy:[epoch.previous.cut(v,1,alpha/2.) for v in maxima.T]
                      for policy,alpha in POLICIES.items()}
    return cuts


def select(ok,score,point,cut):
    """The first strict crossing wins. On a dual crossing prefer the larger excess."""
    v = score-np.asarray(cut)
    j = np.argmax(v,axis=1)
    k = np.arange(len(j))
    sign = np.array(ARM)[j]
    z,p = np.zeros((2,len(ok)))
    z[ok] = sign*np.maximum(0.,v[k,j])
    p[ok] = sign*point[k,j]
    return ok,z,p


def batches(ds,spec,policy):
    for idx,ok,x,labels,y in arms(ds):
        scores = evidence(x[ok],spec['weights'])
        screens = {key:select(ok,*pair,spec['cuts'][key][policy]) for key,pair in scores.items()}
        yield idx,None,screens,labels,y


def validate_network(w,key,*,width=WIDTH):
    if w['mode']!=key or np.any(np.asarray(w['sd'])<=0.):
        raise ValueError('invalid normalization')
    shapes = [(width,),(width,),(width,HIDDEN),(HIDDEN,),(HIDDEN,6),(6,)]
    for v,shape in zip([w['mean'],w['sd'],*w['params']],shapes,strict=True):
        if np.shape(v)!=shape or not np.isfinite(v).all():
            raise ValueError('invalid model weights')


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unknown triple study')
    for key in NAMES:
        validate_network(spec['weights'][key],key)
    for key in METHODS:
        c = np.array([spec['cuts'][key][s] for s in POLICIES])
        if c.shape!=(2,2) or not np.isfinite(c).all() or (c<0.).any() or (c[0]<c[1]).any():
            raise ValueError('invalid triple thresholds')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    ex = examples(epoch.study.data(a.root,'fit'))
    weights = {}
    for mode in NAMES:
        weights[mode] = fit(ex,mode)
        print(mode,weights[mode]['counts'],flush=True)
    cuts = calibrate(epoch.study.data(a.root,'cal'),weights)
    spec = validate(dict(version=1,weights=weights,cuts=cuts))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
