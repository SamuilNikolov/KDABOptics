"""Signed displacement intervals without a position sampling timestamp."""
import json

import numpy as np

from . import untimed_floor as base
from . import untimed_range_trials as transfer
from .aid_distance import huber
from .aid_floor import take
from .history_floor import maxima
from .tag_adapt import COLUMNS,histories

MODEL = base.MODEL.with_name('blind_band.json')
WIDTH = 54+len(COLUMNS)
HIDDEN = 32
METHODS = ('ray','integral','linear','network','conditional')
MODES = ('original','extended')
QUANTILES = np.array([.10,.50,.90])


def inputs(rows,x,ns):
    q = base.summarize(rows,x,ns)
    # Reconstruct extra motion features only from observable linked releases.
    v = histories(rows,ns,q['step'][-1])
    z = np.column_stack((q['features'],*(np.arcsinh(v[k]) for k in COLUMNS)))
    d,s,active = q['pair']
    ray,sigma,_ = q['ray']
    unit = np.hypot(s,.6*q['speed'])
    return dict(base=q,features=z,unit=unit,pair=d,ray=ray,sigma=sigma,active=active)


def standardized(features,model):
    return np.clip((features-model['center'])/model['sd'],-5.,5.)


def fit_net(z,target):
    """Small deterministic three-quantile regressor trained on CPU."""
    if (z.ndim!=2 or z.shape[1]!=WIDTH or target.shape!=(len(z),) or len(z)<2
            or not np.isfinite(z).all() or not np.isfinite(target).all()):
        raise ValueError('invalid training data')
    rng = np.random.default_rng(8731)
    model = dict(center=z.mean(0).tolist(),sd=np.maximum(.05,z.std(0)).tolist(),n=len(z))
    x = standardized(z,model)
    params = [rng.normal(0.,1./np.sqrt(WIDTH),(WIDTH,HIDDEN)),np.zeros(HIDDEN),
              rng.normal(0.,.03,(HIDDEN,3)),np.quantile(target,QUANTILES)]
    m,v = [[np.zeros_like(a) for a in params] for _ in range(2)]
    step = 0
    for _ in range(24):
        order = rng.permutation(len(z))
        for start in range(0,len(z),384):
            idx = order[start:start+384]
            h = np.tanh(x[idx]@params[0]+params[1])
            delta = h@params[2]+params[3]-target[idx,None]
            # Smooth the pinball gradient near zero.
            grad = (1./(1.+np.exp(-np.clip(delta/.035,-40.,40.)))-QUANTILES)/len(idx)
            dh = (grad@params[2].T)*(1.-h*h)
            grads = (x[idx].T@dh,dh.sum(0),h.T@grad,grad.sum(0))
            step += 1
            for i,(p,g) in enumerate(zip(params,grads,strict=True)):
                if i in (0,2):
                    g += 1.e-4*p
                m[i] = .9*m[i]+.1*g
                v[i] = .999*v[i]+.001*g*g
                p -= .003*(m[i]/(1.-.9**step))/(np.sqrt(v[i]/(1.-.999**step))+1.e-8)
    model['params'] = [a.tolist() for a in params]
    return model


def quantiles(z,w):
    a,b,c,d = [np.asarray(p) for p in w['params']]
    values = np.empty((len(z),3))
    for start in range(0,len(z),8192):
        part = standardized(z[start:start+8192],w)
        values[start:start+len(part)] = np.tanh(part@a+b)@c+d
    return np.sort(values,axis=1)


def candidates(q,weights):
    ray,speed,unit = q['ray'],q['base']['speed'],q['unit']
    g,z = q['pair'],q['features']
    w = weights['linear']
    linear = g+w['coef'][0]+standardized(z,w)@w['coef'][1:]
    lo,mid,hi = (g[:,None]+unit[:,None]*quantiles(z,weights['net'])).T
    yield 'ray',(ray-.6*speed,ray,ray+.6*speed,q['sigma'])
    yield 'integral',(g,g,g,unit)
    yield 'linear',(linear,linear,linear,unit)
    yield 'network',(mid,mid,mid,unit)
    yield 'conditional',(lo,mid,hi,np.hypot(5.,.5*(hi-lo)))


def targets(labels):
    """An uncertain link must cover both the displacement and no evidence."""
    y = labels['current']
    verified = labels['verified']
    return np.where(verified,y,np.minimum(y,0.)),np.where(verified,y,np.maximum(y,0.))


def peaks(q,ns,labels,weights):
    lo,hi = targets(labels)
    for key,(a,_,b,s) in candidates(q,weights):
        cost = np.maximum(a-lo,hi-b)/s
        yield key,maxima(np.where(q['active'],cost,-np.inf),ns,9)


def partition(data):
    which = np.arange(len(data[-1])//3)<24*len(base.study.clips('train'))*9
    return take(data,which),take(data,~which)


def train(data):
    meta,rows,x,ns = data
    q = inputs(rows,x,ns)
    labels = base.targets(meta)
    keep = q['active']&labels['verified']
    z = q['features'][keep]
    error = (labels['current']-q['pair'])[keep]
    return dict(linear=huber(z,error),net=fit_net(z,error/q['unit'][keep]))


def calibration(data,weights):
    meta,rows,x,ns = data
    return dict(peaks(inputs(rows,x,ns),ns,base.targets(meta),weights))


def build(root):
    fitting,cal = partition(base.study.data(root/'Untimed','dev'))
    w = train(fitting)
    first = calibration(cal,w)
    second = calibration(transfer.data(root/'UntimedRange','dev'),w)
    cuts = dict(original={},extended={})
    for k in METHODS:
        cuts['original'][k] = base.thresholds(first[k])[0]
        cuts['extended'][k] = max(cuts['original'][k],base.thresholds(second[k])[0])
    return validate(dict(version=1,weights=w,cuts=cuts))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('wrong model')
    def check(value,shape):
        x = np.asarray(value,float)
        if x.shape!=shape or not np.isfinite(x).all():
            raise ValueError('invalid learned values')
        return x
    w = spec['weights']
    for name in ('linear','net'):
        check(w[name]['center'],(WIDTH,))
        if (check(w[name]['sd'],(WIDTH,))<=0.).any():
            raise ValueError('invalid scales')
    check(w['linear']['coef'],(WIDTH+1,))
    for p,d in zip(w['net']['params'],[(WIDTH,HIDDEN),(HIDDEN,),(HIDDEN,3),(3,)],strict=True):
        check(p,d)
    for k in METHODS:
        a,b = [float(check(spec['cuts'][mode][k],())) for mode in MODES]
        if not 0.<=a<=b:
            raise ValueError('invalid interval')
    return spec


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')


def band(part,cut,active):
    a,mid,b,s = part
    if (not np.isfinite(cut) or cut<0. or np.any(s<=0.) or (a>mid).any()
            or (mid>b).any() or not np.isfinite(part).all()):
        raise ValueError('invalid interval')
    lo,hi = a-cut*s,b+cut*s
    d = np.where(active,np.maximum(0.,lo)+np.minimum(0.,hi),0.)
    return lo,mid,hi,d
