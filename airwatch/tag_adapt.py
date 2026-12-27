"""Measure motion scatter on causal optical prefixes with unknown clock quality."""
import json

import numpy as np

from . import aid_floor as aid
from . import tag_precision_trials as steady
from . import tag_transfer_trials as transfer
from .endpoint_fit import stats,posterior
from .epoch_shift import HISTORY
from .history_floor import credit,maxima,predict,quantile,lower
from .split_scan_model import owners

MODEL = aid.MODEL.with_name('tag_adapt.json')
METHODS = ('uniform','trim','split','guard','quantile','adaptive')
MODES = ('common','limited')
LIMITED = ('ms20','ms50','ms100','ms150','ms200','bias','tail')
LEARN = ('quantile','adaptive')
COLUMNS = ('point','step','trim','split','se','pre','post','tail','long','largest','runner',
           'last','last_diff','pre_sd','post_sd','speed','spacing','drift')


def statistics(batch):
    """Fit one interior jump to cumulative motion errors and measure remaining spread."""
    if batch.ndim!=3 or not 5<=batch.shape[1]<=HISTORY or batch.shape[2]<9:
        raise ValueError('need five to twelve fixes')
    n = batch.shape[1]
    y,rhs,p = stats(batch)
    point = posterior(rhs,p)
    z = np.column_stack((np.zeros(len(y)),np.cumsum(y,axis=1)))
    k = np.arange(2,n-1)
    raw = np.cumsum(z,axis=1)
    left,right = raw[:,k-1]/k,(raw[:,[-1]]-raw[:,k-1])/(n-k)
    gain = (right-left)**2*(k*(n-k)/n)
    i = np.arange(len(z))
    j = gain.argmax(1)
    pos = k[j]
    step = (right-left)[i,j]
    prior = np.arange(n)[None,:]<pos[:,None]
    error = z-np.where(prior,left[i,j,None],right[i,j,None])
    sq = error**2
    s = np.sqrt(sq.sum(1)/(n-2))
    pre = np.sqrt((sq*prior).sum(1)/(pos-1))
    post = np.sqrt((sq*(~prior)).sum(1)/(n-pos-1))
    se = np.sqrt(1./pos+1./(n-pos))
    ordered = np.sort(abs(y),axis=1)
    trimmed = np.sqrt((ordered[:,:-1]**2).mean(1)/2.)
    speed = np.linalg.norm(batch[:,:,6:9],axis=2)
    return np.column_stack((point,step,trimmed,s,se,pos,n-pos,error[:,-1],z[:,-1],
                            ordered[:,-1],ordered[:,-2],y[:,-1],np.diff(y,axis=1)[:,-1],
                            pre,post,speed.mean(1),np.diff(batch[:,:,2],axis=1).max(1),
                            speed[:,-1]-speed[:,0]))


def histories(rows,ns,selected):
    if (len(rows)!=ns.sum() or selected.shape!=(len(rows),) or selected.dtype!=bool
            or (ns<0).any() or np.any(selected&(rows[:,0]!=1.))):
        raise ValueError('invalid history layout')
    order = owners(ns)
    n = np.arange(len(rows))
    prev = np.maximum(n-1,0)
    start = (rows[:,1]>0.)|(order!=order[prev])|(rows[prev,0]==0.)
    count = np.minimum(HISTORY,n-np.maximum.accumulate(np.where(start,n,0))+1)
    if np.any(selected&(count<5)):
        raise ValueError('selected a short history')
    out = np.zeros((len(rows),len(COLUMNS)))
    for length in range(5,HISTORY+1):
        where = np.flatnonzero(selected&(count==length))
        for offset in range(0,len(where),1024):
            ends = where[offset:offset+1024]
            out[ends] = statistics(rows[ends[:,None]-np.arange(length)[::-1]])
    return dict(zip(COLUMNS,out.T,strict=True))


def prepare(rows,x,ns):
    q = aid.extract(rows,x,ns,True)
    h,s,active = q['verified']
    r,rs,_ = q['ray']
    v = histories(rows,ns,active)
    sign = np.sign(h)
    # None of these features depend on timestamp error labels or the split profile.
    scatter = np.hypot(2.,v['split']*v['se'])
    features = np.column_stack((q['features'],np.arcsinh(np.column_stack((
        abs(v['point']-h)/s,sign*v['point']/s,abs(v['point']-r)/rs,
        abs(v['step']-h)/s,sign*v['step']/s,v['trim']/s,v['split']/s,
        v['pre'],v['post'],abs(v['tail'])/s,sign*v['long']/s,
        v['largest']/s,v['runner']/s,sign*v['last']/s,sign*v['last_diff']/s,
        v['pre_sd']/s,v['post_sd']/s,v['speed']/s,v['spacing'],v['drift'],
        abs(h)/scatter,abs(v['step'])/scatter,abs(v['point'])/scatter,
        abs(v['point']-v['step'])/scatter,abs(v['point']-v['long'])/scatter)))))
    return dict(h=h,s=s,r=r,active=active,features=features,v=v,scatter=scatter)


def components(q,weights=None):
    h,s,v,active = q['h'],q['s'],q['v'],q['active']
    r = q['r']
    scale = q['scatter']
    yield 'uniform',(h,0.,s,active)
    yield 'trim',(h,0.,np.hypot(s,v['trim']),active)
    yield 'split',(h,0.,np.hypot(.6*s,scale),active)
    # Require the current ray and the two-sided motion estimate to agree with the step.
    good = active&(h*r>0.)&(h*v['step']>0.)
    point = np.sign(h)*np.minimum.reduce((abs(h),abs(v['step']),abs(r)))
    yield 'guard',(point,0.,np.hypot(.6*s,scale),good)
    for key,noise in (('quantile',s),('adaptive',np.hypot(.6*s,scale))):
        allowance = 0. if weights is None else noise*predict(q['features'],weights[key])
        yield key,(h,allowance,noise,active)


def build(root):
    meta,rows,x,ns = transfer.data(root/'TagTransfer','fit')
    inputs = prepare(rows,x,ns)
    labels = aid.targets(meta)
    weights = {}
    for key,(d,_,scale,valid) in components(inputs):
        if key in LEARN:
            y = (abs(d)-credit(d,labels))/scale
            weights[key] = quantile(inputs['features'][valid],y[valid])
    meta,rows,x,ns = steady.data(root/'TagPrecision','dev')
    q = prepare(rows,x,ns)
    labels = aid.targets(meta)
    cuts = {mode:{} for mode in MODES}
    for key,(d,b,s,valid) in components(q,weights):
        z = (abs(d)-b-credit(d,labels))/s
        peaks = maxima(np.where(valid,z,-np.inf),ns,1).reshape(-1,len(steady.CASES))
        for mode in MODES:
            take = [mode=='common' or c in LIMITED for c in steady.CASES]
            cuts[mode][key] = aid.thresholds(peaks[:,take].max(1))[0]
    return validate(dict(version=1,cuts=cuts,weights=weights))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('wrong adaptation model')
    for mode in MODES:
        for k in METHODS:
            z = spec['cuts'][mode][k]
            if not np.isfinite(z) or z<0.:
                raise ValueError('invalid scale multiplier')
    for k in LEARN:
        for field in ('center','sd','coef'):
            a = np.asarray(spec['weights'][k][field],float)
            if (a.shape!=(59+int(field=='coef'),) or not np.isfinite(a).all()
                    or (field=='sd' and (a<=0.).any())):
                raise ValueError('invalid regression')
    return spec


def apply(inputs,spec,mode):
    if mode not in MODES:
        raise ValueError('unknown calibration')
    return {k:lower(p,spec['cuts'][mode][k]) for k,p in components(inputs,spec['weights'])}


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
