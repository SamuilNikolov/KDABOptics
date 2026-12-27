"""Directional geometry allowances and grouped upper-tail training."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import optical_guard as guard
from . import yaw_age_trials as study
from .history_floor import LEVELS,credit,lower,maxima,predict,quantile
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/yaw_age.json'
FITTED = ('row','group','physics')
METHODS = ('recal','angle','envelope','wide','scaled',*FITTED)


def grouped(x,y,groups):
    """Fit a nonnegative allowance against the worst release in a group.

    Use a differentiable maximum and positive part. The response and the
    groups are used only in training. Inference needs one prefix at a time.
    """
    if (x.ndim!=2 or y.shape!=(len(x),) or groups.shape!=y.shape
            or not np.isfinite(x).all() or not np.isfinite(y).all() or len(y)<2):
        raise ValueError('bad training layout')
    _,ix = np.unique(groups,return_inverse=True)
    k = int(ix.max())+1
    if k<2:
        raise ValueError('need independent groups')
    center,sd = x.mean(0),np.maximum(.05,x.std(0))
    a = np.column_stack((np.ones(len(x)),np.clip((x-center)/sd,-4.,4.)))
    b = np.zeros(a.shape[1])
    b[0] = np.quantile(y,.95)
    m,v = np.zeros_like(b),np.zeros_like(b)
    # Encourage small mean allowances but penalize a single large
    # overstatement even when a sequence has many quiet releases.
    tau = .12
    for step in range(1,161):
        raw = a@b
        allowance = tau*np.logaddexp(0.,raw/tau)
        gap = (y-allowance)/tau
        peak = np.full(k,-np.inf)
        np.maximum.at(peak,ix,gap)
        mass = np.exp(gap-peak[ix])
        totals = np.bincount(ix,weights=mass,minlength=k)
        risk = 1./(1.+np.exp(np.clip(-peak-np.log(totals),-50.,50.)))
        g = 1./len(y)-10./k*(risk/totals)[ix]*mass
        grad = a.T@(g/(1.+np.exp(np.clip(-raw/tau,-50.,50.))))
        grad[1:] += .04*b[1:]
        m = .9*m+.1*grad
        v = .999*v+.001*grad**2
        rate = .045 if step<=100 else .012
        b -= rate*(m/(1.-.9**step))/(np.sqrt(v/(1.-.999**step))+1.e-8)
    return dict(center=center.tolist(),sd=sd.tolist(),coef=b.tolist(),n=len(y))


def prior():
    raw = guard.MODEL.read_bytes().replace(b'\r\n',b'\n')
    spec = json.loads(raw)
    guard.validate(spec)
    return spec,sha256(raw).hexdigest()


def prepare(rows,x,ns,old):
    q,v,bank = guard.inputs(rows,x,ns)
    d,speed,scale = q['centered'],q['speed'],q['sigma']
    penalty = scale*predict(bank['retrained'],old['weights']['retrained'])
    angle = np.sin(np.deg2rad(.25))*v['distance']/np.maximum(.075,v['lever'])
    timing = np.where(d<0.,.75,.20)*speed
    wide = np.where(d<0.,1.20,.20)*speed
    envelope = np.maximum(penalty,angle+timing)
    # Use physical magnitudes and signs, never raw absolute bearings or epochs.
    ratio = angle/scale
    ahead = (d>0.).astype(float)
    extra = np.column_stack((ratio,ratio*ahead,timing/scale,wide/scale,
                             penalty/scale,envelope/scale,speed/scale*ahead,
                             np.arcsinh((abs(d)-angle-timing)/scale)))
    features = np.column_stack((bank['orthogonal'],extra))
    budgets = dict(recal=penalty,angle=angle+timing,envelope=envelope,
                   wide=np.maximum(penalty,angle+wide),scaled=penalty)
    return dict(center=d,scale=scale,angle=angle,active=q['active'],features=features,
                budgets=budgets,expanded=np.hypot(scale,.5*np.hypot(angle,timing)))


def components(q,weights):
    for key,budget in q['budgets'].items():
        scale = q['expanded'] if key=='scaled' else q['scale']
        yield key,(q['center'],budget,scale,q['active'])
    for key in FITTED:
        budget = q['scale']*predict(q['features'],weights[key])
        if key=='physics':
            budget = budget+q['budgets']['angle']
        yield key,(q['center'],budget,q['scale'],q['active'])


def build(folder):
    meta,rows,x,ns = study.data(folder,'dev')
    old,digest = prior()
    q = prepare(rows,x,ns,old)
    labels = guard.base.targets(meta)
    ncase = len(study.CASES)
    stride = 3*ncase
    stop = 24*len(study.clips('train'))*stride
    end = ns[:stop].sum()
    mask = q['active'] & (np.arange(len(rows))<end)
    g = owners(ns)[mask]//stride
    x = q['features'][mask]
    y = ((abs(q['center'])-credit(q['center'],labels))/q['scale'])[mask]
    residual = y-(q['budgets']['angle']/q['scale'])[mask]
    weights = dict(row=quantile(x,y),group=grouped(x,y,g),physics=grouped(x,residual,g))
    cuts = {}
    for k,(d,budget,scale,active) in components(q,weights):
        excess = (abs(d)-budget-credit(d,labels))/scale
        groups = maxima(np.where(active,excess,-np.inf)[end:],ns[stop:],ncase)
        ordered = np.sort(groups)
        cuts[k] = []
        for level in LEVELS:
            rank = int(np.ceil((len(groups)+1)*(1.-level)))
            if rank>len(groups) or not np.isfinite(ordered[rank-1]):
                raise ValueError('insufficient calibration support')
            cuts[k].append(max(0.,float(ordered[rank-1])))
    result = dict(version=1,source=digest,levels=list(LEVELS),weights=weights,cuts=cuts)
    validate(result)
    return result


def validate(spec):
    old,digest = prior()
    if spec['version']!=1 or spec['levels']!=list(LEVELS) or spec['source']!=digest:
        raise ValueError('wrong baseline calibration')
    for key in FITTED:
        for label in ('coef','center','sd'):
            v = np.asarray(spec['weights'][key][label],float)
            if (v.shape!=(50+int(label=='coef'),) or not np.isfinite(v).all()
                    or label=='sd' and (v<=0.).any()):
                raise ValueError('invalid regression weights')
    for k in METHODS:
        c = np.asarray(spec['cuts'][k],float)
        if c.shape!=(len(LEVELS),) or not np.isfinite(c).all() or (c<0.).any() or np.any(np.diff(c)>0.):
            raise ValueError('invalid cut')
    return old


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec


def limits(q,old,spec,j):
    parts = dict(components(q,spec['weights']))
    out = {k:lower(part,spec['cuts'][k][j]) for k,part in parts.items()}
    out['prior'] = lower(parts['recal'],old['cuts']['retrained'][j])
    return out
