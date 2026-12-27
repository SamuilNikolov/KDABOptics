"""Causal tests for reported positions falling behind a camera track at 1 Hz."""
import json

import numpy as np

from . import backward_trials as study
from . import backward_extended as extended
from . import transient_guard as prior
from .aid_floor import take
from .anchor_floor import targets
from .speed_gate_train import logistic

MODEL = prior.MODEL.with_name('backward_model.json')
LAGS = prior.api.transport.LAGS
BASE = len(LAGS)*len(prior.api.transport.COLUMNS)
EXTRA = ('speed_change','normal_accel','lateral','residual','along','duration_error',
         'optical_motion','optical_scale','cosine','chord_ratio')
WIDTH = BASE+len(LAGS)*len(EXTRA)
HIDDEN = 32
TRAIN = ('short','mixed')
BUDGETS = ('standard','expanded')
METHODS = ('margin','bridge','linear','compact','motion','confirm','constrained')


def motion(rows,q):
    """Rotation-invariant velocity and chord contrasts, without absolute position."""
    t = rows[:,2]
    p,v = rows[:,3:6],rows[:,6:9]
    speed = q['speed']
    def norm(x):
        return np.linalg.norm(x,axis=1)
    def dot(a,b):
        return (a*b).sum(1)
    def unit(x):
        return x/np.maximum(.01,norm(x))[:,None]
    values = [q['x']]
    for lag in LAGS:
        # Count is reset by a missing link, non-comparable time or excessive turn.
        i = np.maximum(0,np.arange(len(t))-lag)
        valid = q['count']>=lag
        dt = np.maximum(.25,t-t[i])
        u = .5*(v+v[i])
        direction = unit(u)
        chord = p-p[i]
        change = v-v[i]
        normal = change-dot(change,direction)[:,None]*direction
        along = dot(chord,direction)
        lateral = chord-along[:,None]*direction
        phase = along/np.maximum(1.,norm(u))-dt
        optical = q['ray']-q['ray'][i]
        sigma = np.hypot(q['sigma'],q['sigma'][i])
        z = (speed-speed[i],norm(normal)/dt,dot(lateral,unit(normal)),norm(lateral),
             along-dt*norm(u),phase,optical,optical/sigma,
             1.-dot(unit(v),unit(v[i])),along/np.maximum(1.,dt*norm(u)))
        values.append(np.arcsinh(np.where(valid[:,None],np.column_stack(z),0.)))
    return np.column_stack(values)


def split(root,wide,calibration):
    module,folder = (extended,'BackwardExtended') if wide else (study,'BackwardAge')
    ds = module.data(root/folder,'dev')
    n = len(ds[-1])//3
    if n!=72*14*9:
        raise ValueError('expected the complete development split')
    return take(ds,(np.arange(n)>=n//2)==calibration)


def examples(ds):
    meta,rows,_,ns = ds
    q = prior.api.transport.features(rows,ns)
    truth = targets(meta)
    use = q['valid']&(q['level']< -10.)
    y = truth['current'][use]
    ok = truth['verified'][use]&(y< -10.)
    return motion(rows,q)[use],ok,-y


def normalize(x,w):
    return np.clip((x-w['center'])/w['sd'],-5.,5.)


def train(x,ok,amount):
    """Binary log loss and conditional pseudo-Huber error for a true backward shift."""
    rng = np.random.default_rng(37271)
    w = dict(center=x.mean(0).tolist(),sd=np.maximum(.05,x.std(0)).tolist(),
             n=len(x),positive=int(ok.sum()))
    x = normalize(x,w)
    p = [rng.normal(0.,1./np.sqrt(x.shape[1]),(x.shape[1],HIDDEN)),np.zeros(HIDDEN),
         rng.normal(0.,.04,(HIDDEN,2)),np.array([-1.,1.5])]
    m,s = [[np.zeros_like(a) for a in p] for _ in range(2)]
    step = 0
    for _ in range(24):
        idx = rng.permutation(len(x))
        for start in range(0,len(x),384):
            j = idx[start:start+384]
            z = x[j]
            h = np.tanh(z@p[0]+p[1])
            logit,value = (h@p[2]+p[3]).T
            d = value-amount[j]/40.
            grad = np.column_stack((1./(1.+np.exp(-logit.clip(-40.,40.)))-ok[j],
                                    .6*ok[j]*d/np.hypot(.15,d)))/len(j)
            dh = (grad@p[2].T)*(1.-h*h)
            step += 1
            for k,g in enumerate((z.T@dh,dh.sum(0),h.T@grad,grad.sum(0))):
                if k in (0,2):
                    g += 1.e-4*p[k]
                m[k] = .9*m[k]+.1*g
                s[k] = .999*s[k]+.001*g*g
                p[k] -= .003*(m[k]/(1.-.9**step))/(np.sqrt(s[k]/(1.-.999**step))+1.e-8)
    w['params'] = [a.tolist() for a in p]
    return w


def infer(x,w):
    a,b,c,d = map(np.asarray,w['params'])
    out = np.empty((len(x),2))
    for start in range(0,len(x),8192):
        z = normalize(x[start:start+8192],w)
        out[start:start+len(z)] = np.tanh(z@a+b)@c+d
    return np.logaddexp(0.,out[:,0]),-np.maximum(10.0001,40.*out[:,1])


def regress(x,w):
    z = np.clip((x-w['mean'])/w['sd'],-4.,4.)
    return np.logaddexp(0.,z@w['coef']+w['intercept'])


def proposals(rows,ns,q,x,w,cap):
    level,speed,unit = q['level'],q['speed'],q['unit']
    use = q['valid']&(level< -10.)
    margin = np.maximum(0.,-level-cap*speed-10.)/unit
    drift = np.hypot(4.,np.hypot(.14*speed,1.8*q['span']))
    jump = np.maximum(0.,-q['step']-cap*speed-10.)/drift
    # In the physical methods assign the midpoint of the allowed age interval.
    baseline = level+.5*cap*speed
    yield 'margin',np.where(use,margin,0.),baseline
    yield 'bridge',np.where(use,np.minimum(jump,margin),0.),baseline
    short,d = infer(q['x'],w['compact'])
    neural,point = infer(x,w['motion'])
    z = np.where(use,neural,0.)
    yield 'linear',np.where(use,regress(x,w['linear']),0.),point
    yield 'compact',np.where(use,short,0.),d
    yield 'motion',z,point
    yield 'confirm',prior.persistence(z,rows,ns),point
    yield 'constrained',np.where(margin>0.,z,0.),point


def calibrate(ds,weights):
    _,rows,_,ns = ds
    q = prior.api.transport.features(rows,ns)
    x = motion(rows,q)
    records = {}
    for name,w in weights.items():
        for budget,cap in zip(BUDGETS,(1.8,2.8),strict=True):
            for key,z,_ in proposals(rows,ns,q,x,w,cap):
                records[name,budget,key] = prior.peak(z,ns)[:,0]
    return records


def build(root):
    a,b = [examples(split(root,i,False)) for i in (False,True)]
    weights = {}
    for name,parts in zip(TRAIN,((a,),(a,b)),strict=True):
        x,ok,y = [np.concatenate(v) for v in zip(*parts,strict=True)]
        weights[name] = dict(linear=logistic(x,ok),compact=train(x[:,:BASE],ok,y),
                             motion=train(x,ok,y))
    v,r = [calibrate(split(root,i,True),weights) for i in (False,True)]
    # Paired modifications of the same trajectories count once, not twice.
    cuts = {}
    for name in TRAIN:
        cuts[name] = {}
        for budget in BUDGETS:
            cuts[name][budget] = {}
            for key in METHODS:
                k = name,budget,key
                peak = v[k] if budget=='standard' else np.maximum(v[k],r[k])
                cuts[name][budget][key] = prior.cutoff(peak,.01)
    return validate(dict(version=1,weights=weights,cuts=cuts))


def validate(spec):
    def check(a,shape,positive=False):
        x = np.asarray(a,float)
        if x.shape!=shape or not np.isfinite(x).all() or (positive and (x<=0.).any()):
            raise ValueError('invalid backward coefficients')
    if spec['version']!=1:
        raise ValueError('unknown model')
    for name in TRAIN:
        w = spec['weights'][name]
        for k in ('mean','sd','coef'):
            check(w['linear'][k],(WIDTH,),k=='sd')
        check(w['linear']['intercept'],())
        for k,n in (('compact',BASE),('motion',WIDTH)):
            check(w[k]['center'],(n,))
            check(w[k]['sd'],(n,),True)
            for a,shape in zip(w[k]['params'],((n,HIDDEN),(HIDDEN,),(HIDDEN,2),(2,)),strict=True):
                check(a,shape)
        for budget in BUDGETS:
            cuts = [spec['cuts'][name][budget][k] for k in METHODS]
            check(cuts,(len(METHODS),))
            if min(cuts)<0.:
                raise ValueError('invalid backward threshold')
    return spec


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')


def front(q,reference):
    z,p = prior.score(q,reference['net'])
    agree = (q['endpoint']>10.)&(q['step']>10.)
    return agree&(z>reference['cuts']['direction']['both'][0]),p


def streams(rows,ns,spec,reference):
    for mode,key,end,point in prior.streams(rows,ns,reference):
        if (mode,key) in (('worst','joint'),('direction','both')):
            yield mode,key,end,point
    q = prior.api.transport.features(rows,ns)
    x = motion(rows,q)
    ahead,forward = front(q,reference)
    for name in TRAIN:
        for budget,cap in zip(BUDGETS,(1.8,2.8),strict=True):
            w = spec['weights'][name]
            for key,z,point in proposals(rows,ns,q,x,w,cap):
                if name=='mixed' and key in ('margin','bridge'):
                    continue
                negative = z>spec['cuts'][name][budget][key]
                j = np.flatnonzero(ahead|negative)
                yield name+'_'+budget,key,j,np.where(ahead[j],forward[j],point[j])
