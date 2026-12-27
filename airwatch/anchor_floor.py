"""Causal lower bounds on current displacement using the latest camera ray."""
import json
from pathlib import Path

import numpy as np

from . import anchor_trials as study
from .history_floor import credit,lower,maxima,predict,quantile,LEVELS
from .rebound import FEATURES,POLICIES
from .rebound_model import features
from .rebound_trials import FIELDS
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/anchor_floor.json'
METHODS = ('step','ray','one_sided','wide','linked','two','intersection','fit','joint')
FIT = 24


def targets(meta):
    def field(name):
        return meta[:,study.META.index(name)]
    return dict(current=field('current'),low=field('low'),high=field('high'),
                verified=field('verified')>0.,lag=field('decision'))


def projection(rows):
    """Signed along-track distance implied by the delivered exposure, in metres."""
    if (rows.ndim!=2 or rows.shape[1]!=len(FIELDS) or not np.isfinite(rows).all()
            or np.any((rows[:,0]!=0.)&(rows[:,0]!=1.))):
        raise ValueError('invalid observation layout')
    t,p,v = rows[:,2],rows[:,3:6],rows[:,6:9]
    exposure,q,lever = rows[:,9],rows[:,10:13],rows[:,13]
    speed = np.linalg.norm(v,axis=1)
    if np.any((rows[:,0]>0.) & ((abs(np.linalg.norm(q,axis=1)-1.)>1.e-4)
             | (lever<0.) | (lever>1.00001)
             | (abs(np.sum(q*v,axis=1)-lever*speed)>.0001))):
        raise ValueError('inconsistent ray geometry')
    active = ((rows[:,0]>0.) & (lever>=.075) & (speed>=8.) & (speed<=90.)
              & (abs(exposure-t)<=.25))
    denominator = np.maximum(.075,lever)
    direct = ((p+(exposure-t)[:,None]*v)*q).sum(axis=1)/denominator
    sigma = np.hypot(np.hypot(3.,.00035*np.linalg.norm(p,axis=1))/denominator,.09*speed)
    return direct,sigma,speed,active


def pack(rows,x,ns):
    if ns.sum()!=len(rows) or len(x)!=len(rows) or np.any(ns<0):
        raise ValueError('different optical histories')
    direct,sigma,speed,active = projection(rows)
    d,valid,_,_,camera = features(x)
    step = d[:,0]
    spread = np.maximum(.5,x[:,0,FEATURES.index('uncertainty')])
    centered = direct+.25*speed
    signed = np.sign(centered)
    prev = np.maximum(np.arange(len(direct))-1,0)
    group = owners(ns)
    paired = (active & active[prev] & (rows[:,1]==0.) & (group==group[prev])
              & (rows[:,2]-rows[prev,2]>=.25) & (rows[:,2]-rows[prev,2]<=3.25))
    previous = np.where(paired,centered[prev],0.)
    f = np.column_stack((signed,np.arcsinh(direct/sigma),np.arcsinh(centered/sigma),
                         np.arcsinh(abs(centered)/sigma),np.arcsinh(speed/sigma),
                         np.log(sigma),rows[:,13],paired,np.arcsinh(previous/sigma),
                         np.arcsinh(abs(centered-previous)/sigma),
                         np.arcsinh(signed*previous/sigma)))
    joint = np.column_stack((f,valid[:,0],np.arcsinh(signed*step/spread),
                             np.arcsinh(abs(centered-step)/sigma),camera[:,0]))
    return dict(direct=direct,sigma=sigma,speed=speed,active=active,
                centered=centered,step=step,spread=spread,history=valid[:,0],
                previous=previous,paired=paired,wide=rows[:,13]>=.20,fit=f,joint=joint)


def components(q,weights):
    d,sigma,v = q['direct'],q['sigma'],q['speed']
    active,center = q['active'],q['centered']
    step,history = q['step'],q['history']
    previous = q['previous']
    # Nominal extra age can explain a backward shift. An earlier measured
    # position alone cannot make the reported point lead the image.
    budget = np.where(d<0.,1.35*v,0.)
    overlap = np.sign(center)*np.minimum(abs(center),abs(step))
    recent = np.sign(center)*np.minimum(abs(center),abs(previous))
    out = dict(step=(step,.75*v,q['spread'],history),
               ray=(center,.75*v,sigma,active),
               one_sided=(d,budget,sigma,active),
               wide=(d,budget,sigma,active & q['wide']),
               linked=(d,budget,sigma,active & history),
               two=(recent,.75*v,sigma,q['paired'] & (center*previous>0.)),
               intersection=(overlap,.75*v,sigma,active & history & (step*center>0.)))
    for method in ('fit','joint'):
        out[method] = center,predict(q[method],weights[method])*sigma,sigma,active
    return out


def build(folder):
    meta,rows,x,ns = study.data(folder,'dev')
    q = pack(rows,x,ns)
    labels = targets(meta)
    ncase = len(study.CASES)
    stop = FIT*len(study.clips('train'))*ncase*3
    end = ns[:stop].sum()
    mask = (np.arange(len(x))<end) & q['active']
    d = q['centered']
    y = (abs(d)-credit(d,labels))/q['sigma']
    weights = {k:quantile(q[k][mask],y[mask]) for k in ('fit','joint')}
    cuts = {}
    for method,(d,budget,scale,active) in components(q,weights).items():
        excess = (abs(d)-budget-credit(d,labels))/scale
        groups = maxima(np.where(active,excess,-np.inf)[end:],ns[stop:],ncase)
        ordered = np.sort(groups)
        cuts[method] = []
        for alpha in LEVELS:
            rank = int(np.ceil((len(groups)+1)*(1.-alpha)))
            if rank>len(ordered) or not np.isfinite(ordered[rank-1]):
                raise ValueError('insufficient calibration support')
            cuts[method].append(max(0.,float(ordered[rank-1])))
    return validate(dict(version=1,fields=list(FIELDS),features=list(FEATURES),
                         policies=list(POLICIES),levels=list(LEVELS),weights=weights,cuts=cuts))


def validate(spec):
    if (spec['version']!=1 or spec['fields']!=list(FIELDS) or spec['features']!=list(FEATURES)
            or spec['policies']!=list(POLICIES) or spec['levels']!=list(LEVELS)):
        raise ValueError('invalid schema')
    for method,n in (('fit',11),('joint',32)):
        for k in ('coef','center','sd'):
            a = np.asarray(spec['weights'][method][k],float)
            if (a.shape!=(n+int(k=='coef'),) or not np.isfinite(a).all()
                    or (k=='sd' and (a<=0.).any())):
                raise ValueError('invalid quantile model')
    for name in METHODS:
        v = np.asarray(spec['cuts'][name],float)
        if (v.shape!=(len(LEVELS),) or not np.isfinite(v).all()
                or np.any(v<0.) or np.any(np.diff(v)>0.)):
            raise ValueError('invalid calibration')
    return spec


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec
