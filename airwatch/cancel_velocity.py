"""Can a velocity change expose a shift that position alone can barely reveal?"""
import json

import numpy as np

from . import cancel_fit_trials as train
from . import age_cancel_trials as held
from .aid_floor import take,targets
from .anchor_floor import projection
from .blind_band import MODEL as EARLIER
from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan_model import owners

MODEL = EARLIER.with_name('cancel_velocity.json')
METHODS = ('kink','velocity','motion','camera','joint','interaction')
ALPHAS = (.02,.10)


def windows(rows,ns):
    """Every feature window has five distinct, contiguous, linked releases."""
    if ns.sum()!=len(rows) or (ns<0).any():
        raise ValueError('invalid history')
    direct,sigma,speed,active = projection(rows)
    end = np.arange(4,len(rows))
    idx = end[:,None]+np.arange(-4,1)
    dt = np.diff(rows[idx,2],axis=1)
    group = owners(ns)
    valid = ((group[end]==group[end-4]) & active[idx].all(1)
             & (rows[idx[:,1:],1]==0.).all(1) & ((dt>=.25)&(dt<=3.25)).all(1))
    idx,end = idx[valid],end[valid]
    t = rows[idx,2]
    v = rows[idx,6:9]
    axis = v[:,-1]/speed[end,None]
    along = (v*axis[:,None,:]).sum(2)
    dt = np.diff(t,axis=1)
    dv = np.diff(v,axis=1)
    a = np.diff(along,axis=1)
    lateral = np.linalg.norm(dv-a[:,:,None]*axis[:,None,:],axis=2)
    # For each possible delayed increment estimate acceleration on the other three.
    slope = (a.sum(1,keepdims=True)-a)/(dt.sum(1,keepdims=True)-dt)
    innovation = a-slope*dt
    kink = (innovation**2-(innovation+.9*slope)**2)/2.
    velocity = np.column_stack((a,a/dt,lateral,slope,innovation,kink))
    dp = np.diff(rows[idx,3:6],axis=1)
    y = (dp*axis[:,None,:]).sum(2)-.5*dt*(along[:,1:]+along[:,:-1])
    lag = y/speed[end,None]
    motion = np.column_stack((lag,abs(lag),lag.sum(1),abs(lag.sum(1)),abs(lag).max(1)))
    residual = (direct[idx]+.25*speed[idx])/sigma[idx]
    camera = np.column_stack((residual,abs(residual),np.diff(residual,axis=1)))
    joint = np.column_stack((velocity,motion,camera))
    # Require a velocity surprise to coincide with a small position innovation.
    gate = np.exp(-.5*(lag/.25)**2)
    interactions = np.column_stack((joint,gate*kink,gate*innovation,gate*abs(innovation),
                                    kink*lag,np.diff(residual,axis=1)*innovation))
    return end,dict(kink=kink.max(1),velocity=velocity,motion=motion,
                    camera=camera,joint=joint,interaction=interactions)


def data(dataset):
    # No scenario metadata passes to windows or predict.
    meta,rows,_,ns = dataset
    end,x = windows(rows,ns)
    truth = targets(meta)
    return ns,truth,end,x


def predict(x,params):
    for key in METHODS:
        yield key,x[key] if key=='kink' else probability(x[key],params[key])


def calibration(z,idx,ns):
    """One maximum per matched group across three control age levels."""
    values = np.full(len(ns),-np.inf)
    np.maximum.at(values,idx,z)
    maxima = np.sort(values.reshape(-1,3,3)[:,:,0].max(1))
    cuts = []
    for alpha in ALPHAS:
        rank = int(np.ceil((len(maxima)+1)*(1.-alpha)))
        cut = float(maxima[rank-1])
        if not np.isfinite(cut):
            raise ValueError('insufficient calibration')
        cuts.append(cut)
    return cuts


def subset(dataset,start,stop):
    # Only the three coincident conditions. Control, forward, backward in each.
    index = np.arange(len(dataset[-1])//3)
    return take(dataset,(index%3==1)&(index//9>=start)&(index//9<stop))


def build(folder):
    dataset = train.data(folder,'dev')
    split = 24*len(train.clips('train'))
    ns,truth,end,x = data(subset(dataset,0,split))
    idx = owners(ns)[end]
    select = (idx%3==0)|(idx%9==4)
    labels = (idx%9==4)&(truth['current'][end]>0.)&truth['verified'][end]
    params = {key:logistic(matrix[select],labels[select]) for key,matrix in x.items()
              if key!='kink'}
    ns,_,end,x = data(subset(dataset,split,2*split))
    idx = owners(ns)[end]
    cuts = {key:calibration(z,idx,ns) for key,z in predict(x,params)}
    return validate(dict(version=1,weights=params,cuts=cuts))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unsupported version')
    widths = dict(velocity=24,motion=11,camera=14,joint=49,interaction=69)
    for key,n in widths.items():
        w = spec['weights'][key]
        for k in ('mean','sd','coef'):
            a = np.asarray(w[k],float)
            if a.shape!=(n,) or not np.isfinite(a).all() or (k=='sd' and (a<=0.).any()):
                raise ValueError('invalid coefficients')
        if not np.isfinite(w['intercept']):
            raise ValueError('invalid intercept')
    for k in METHODS:
        a,b = spec['cuts'][k]
        if not np.isfinite([a,b]).all() or a<b:
            raise ValueError('invalid calibration')
    return spec


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
