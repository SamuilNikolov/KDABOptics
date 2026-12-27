"""Signed lower limits calibrated over every eligible optical prefix of a short episode."""
import json
from pathlib import Path

import numpy as np

from . import rebound_model as original
from . import shape_trials as shape
from .rebound import FEATURES,POLICIES
from .rebound_trials import META
from .return_model import banks
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/history_floor.json'
LEVELS = (.02,.05)
METHODS = ('sigma','age75','age105','mixed','agree','motion','camera')
CONTEXTS = ('fixed','dynamic')
WIDTHS = dict(motion=40,camera=61)


def quantile(x,y):
    """Ridge-smoothed upper quantile of normalized overstatement."""
    if (x.ndim!=2 or y.shape!=(len(x),) or len(x)<2 or not np.isfinite(x).all()
            or not np.isfinite(y).all()):
        raise ValueError('invalid training examples')
    center,sd = x.mean(0),np.maximum(.05,x.std(0))
    a = np.column_stack((np.ones(len(x)),np.clip((x-center)/sd,-4.,4.)))
    beta = np.zeros(a.shape[1])
    beta[0] = np.quantile(y,.90)
    penalty = .003*np.eye(len(beta))
    penalty[0,0] = 0.
    width = .2
    def loss(b):
        r = y-a@b
        return (width*np.logaddexp(0.,r/width)-.1*r).mean()+.5*b@penalty@b
    for _ in range(50):
        prob = 1./(1.+np.exp(np.clip((a@beta-y)/width,-40.,40.)))
        gradient = a.T@(.1-prob)/len(y)+penalty@beta
        hessian = (a.T*(prob*(1.-prob)))@a/(width*len(y))+penalty
        step = np.linalg.solve(hessian,gradient)
        if np.max(abs(step))<1.e-7:
            break
        before = loss(beta)
        for j in range(24):
            b = beta-step*(.5**j)
            if loss(b)<before:
                beta = b
                break
        else:
            break
    return dict(center=center.tolist(),sd=sd.tolist(),coef=beta.tolist(),n=len(y))


def predict(x,weights):
    b = np.asarray(weights['coef'])
    return np.maximum(0.,b[0]+np.clip((x-weights['center'])/weights['sd'],-4.,4.)@b[1:])


def fixed(dataset):
    meta,x,ns,truth = dataset
    verified = meta[:,META.index('verified')]>0.
    current = np.where(meta[:,META.index('early')]>0.,0.,truth)
    return x,ns,dict(current=current,low=np.minimum(0.,current),high=np.maximum(0.,current),
                     verified=verified,lag=meta[:,META.index('decision')])


def dynamic(folder,part):
    meta,x,ns = shape.data(folder,part)
    def field(name):
        return meta[:,shape.META.index(name)].astype(float)
    return x,ns,dict(current=field('current'),low=field('low'),high=field('high'),
                     verified=field('verified')>0.,lag=field('decision'))


def credit(d,labels,history=False):
    if history:
        supported = np.where(d>0.,labels['high'],-labels['low'])
    else:
        supported = np.maximum(0.,np.sign(d)*labels['current'])
    return np.where(labels['verified'],supported,0.)


def train(folder):
    x,_,labels = fixed(original.data(folder,'fit'))
    d,valid,_,_,motion,camera = banks(x)
    scale = np.maximum(.5,x[:,0,FEATURES.index('uncertainty')])
    y = (abs(d)-credit(d,labels))/scale
    return {k:quantile(v[valid],y[valid]) for k,v in (('motion',motion),('camera',camera))}


def components(x,weights):
    """Estimator input excludes time, truth, scenario, identity and agreement labels."""
    d,valid,_,_,motion,camera = banks(x)
    _,active,_,_,_ = original.features(x)
    sigma = np.maximum(.5,x[:,:,FEATURES.index('uncertainty')])
    speed = np.maximum(8.,x[:,0,FEATURES.index('speed')])
    mixed = x[:,2,FEATURES.index('distance')]
    agree = valid & active[:,2] & (mixed*d>0.)
    nearest = np.sign(d)*np.minimum(abs(d),abs(mixed))
    return dict(sigma=(d,0.,sigma[:,0],valid),
                age75=(d,.75*speed,sigma[:,0],valid),
                age105=(d,1.05*speed,sigma[:,0],valid),
                mixed=(mixed,.75*speed,sigma[:,2],active[:,2]),
                agree=(nearest,.75*speed,sigma[:,0],agree),
                motion=(d,predict(motion,weights['motion'])*sigma[:,0],sigma[:,0],valid),
                camera=(d,predict(camera,weights['camera'])*sigma[:,0],sigma[:,0],valid))


def maxima(values,ns,ncase):
    if (ns.ndim!=1 or np.any(ns<0) or len(ns)%(3*ncase) or ns.sum()!=len(values)
            or np.isnan(values).any()):
        raise ValueError('invalid group layout')
    peak = np.full(len(ns),-np.inf)
    np.maximum.at(peak,owners(ns),values)
    return peak.reshape(-1,3*ncase).max(1)


def calibrate(dataset,weights,ncase):
    x,ns,labels = dataset
    cuts = {}
    for method,(d,budget,scale,active) in components(x,weights).items():
        excess = (abs(d)-budget-credit(d,labels))/scale
        peak = np.sort(maxima(np.where(active,excess,-np.inf),ns,ncase))
        cuts[method] = []
        for level in LEVELS:
            rank = int(np.ceil((len(peak)+1)*(1.-level)))
            if rank>len(peak) or not np.isfinite(peak[rank-1]):
                raise ValueError('insufficient calibration support')
            cuts[method].append(max(0.,float(peak[rank-1])))
    return cuts


def validate(spec):
    if (spec['version']!=1 or spec['features']!=list(FEATURES)
            or spec['policies']!=list(POLICIES) or spec['levels']!=list(LEVELS)):
        raise ValueError('different calibration schema')
    for key,width in WIDTHS.items():
        for field in ('center','sd','coef'):
            v = np.asarray(spec['weights'][key][field],float)
            if (v.shape!=(width+int(field=='coef'),) or not np.isfinite(v).all()
                    or field=='sd' and (v<=0.).any()):
                raise ValueError('invalid quantile weights')
    for context in CONTEXTS:
        for method in METHODS:
            v = np.asarray(spec['cuts'][context][method],float)
            if (v.shape!=(len(LEVELS),) or not np.isfinite(v).all() or
                    np.any(v<0.) or np.any(np.diff(v)>0.)):
                raise ValueError('invalid thresholds')
    return spec


def freeze(root,path):
    weights = train(root/'Rebound')
    a = calibrate(fixed(original.data(root/'Rebound','cal')),weights,len(original.CASES))
    b = calibrate(dynamic(root/'Shape','dev'),weights,len(shape.CASES))
    spec = validate(dict(version=1,features=list(FEATURES),policies=list(POLICIES),
                         levels=list(LEVELS),weights=weights,cuts=dict(fixed=a,dynamic=b)))
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec


def lower(component,cut):
    d,budget,scale,active = component
    if not np.isfinite(cut) or cut<0.:
        raise ValueError('invalid cut')
    return np.where(active,np.sign(d)*np.maximum(0.,abs(d)-budget-cut*scale),0.)
