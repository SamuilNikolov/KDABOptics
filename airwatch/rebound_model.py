"""Evaluate competing models of hidden state age without access to event time."""
import json
from pathlib import Path

import numpy as np

from .rebound import FEATURES,POLICIES
from .rebound_cache import schema,unpack
from .rebound_trials import CASES,META,SETS,SIGNS,design
from .revision_trials import clips
from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan_model import owners

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/rebound.json'
MODES = dict(short=('ordinary','temporary','drift','outage'),
             wide=('ordinary','temporary','drift','outage','sustained','recovery'))
METHODS = POLICIES+('motion','camera','choose')
ALPHA = .02


def data(folder,part):
    if part not in ('fit','cal','test'):
        raise ValueError('invalid partition')
    split = 'test' if part=='test' else 'dev'
    role,start,n = SETS[split]
    if split=='dev':
        n //= 2
        start += n*(part=='cal')
    target = folder/'Fits'
    if json.loads((target/'schema.json').read_text())!=schema():
        raise ValueError('incompatible fits')
    lengths,rows,labels = [],[],[]
    for i in range(start,start+n):
        size,_ = design(split,i)
        ns,a = unpack(target/f'{i}.gz',i,role)
        lengths.append(ns)
        rows.append(a)
        labels.extend([s*size for s in SIGNS]*len(clips(role))*len(CASES))
    a = np.concatenate(rows)
    ns = np.concatenate(lengths).astype(int)
    x = a[:,len(META):].reshape(-1,len(POLICIES),len(FEATURES)).astype(float)
    return a[:,:len(META)],x,ns,np.repeat(labels,ns)


def features(x):
    if x.ndim!=3 or x.shape[1:]!=(len(POLICIES),len(FEATURES)) or not np.isfinite(x).all():
        raise ValueError('invalid fit matrix')
    f = dict(zip(FEATURES,x.transpose(2,0,1),strict=True))
    d = f['distance']
    active = ((abs(d)>=7.) & (f['uncertainty']>0.) & (f['leverage']>.3)
              & (f['gain']>.15) & (f['aligned']>=.5))
    noise = np.maximum(.1,f['uncertainty'])
    evidence = np.arcsinh(f['log_ratio'])
    agreement = f['agreement']
    span = abs(d)/noise
    margin = (abs(d)-.75*f['speed'])/noise
    main = np.stack((evidence,np.minimum(evidence,2.),np.log(noise),agreement,
                     np.minimum(span,5.),np.arcsinh(margin),f['peak'],f['return_mass'],
                     f['lasting_mass'],np.arcsinh(abs(d-d[:,[0]])/noise),
                     np.arcsinh(abs(d-d[:,[2]])/noise)),axis=2)
    optical = np.stack((np.arcsinh(f['leverage']),np.arcsinh(f['gain']),f['aligned'],
                        np.arcsinh(f['level']),np.arcsinh(f['contrast']),
                        np.arcsinh(f['noise']),np.arcsinh(abs(f['contrast']-f['leverage']))),axis=2)
    return d,active,f['log_ratio'],main,np.concatenate((main,optical),axis=2)


def train(folder):
    meta,x,ns,truth = data(folder,'fit')
    d,active,_,motion,camera = features(x)
    group = np.array(CASES)[owners(ns)//3%len(CASES)]
    usable = active & np.isin(group,MODES['wide'])[:,None]
    label = ((meta[:,META.index('early')]==0.) & (meta[:,META.index('verified')]>0.))
    positive = label[:,None] & (truth[:,None]*d>0.) & (abs(d-truth[:,None])<=5.)
    return {name:logistic(bank[usable],positive[usable].astype(float))
            for name,bank in (('motion',motion),('camera',camera))}


def scores(x,weights):
    d,active,ratio,motion,camera = features(x)
    out = {name:(np.where(active[:,j],ratio[:,j],-np.inf),d[:,j])
           for j,name in enumerate(POLICIES)}
    for name,bank in (('motion',motion),('camera',camera)):
        p = np.where(active,probability(bank,weights[name]),-np.inf)
        out[name] = p[:,2],d[:,2]
        if name=='camera':
            i,j = np.arange(len(p)),p.argmax(axis=1)
            out['choose'] = p[i,j],d[i,j]
    return out


def thresholds(score,ns):
    peak = np.full(len(ns),-np.inf)
    np.maximum.at(peak,owners(ns),score)
    ctrl = peak[::3].reshape(-1,len(CASES))
    rank = int(np.ceil((len(ctrl)+1)*(1.-ALPHA)))
    cuts = {}
    for mode,group in MODES.items():
        worst = ctrl[:,[CASES.index(case) for case in group]].max(axis=1)
        if rank>len(worst) or not np.isfinite(np.sort(worst)[rank-1]):
            raise ValueError('too few controls')
        cuts[mode] = float(np.sort(worst)[rank-1])
    return cuts


def validate(spec):
    if (spec['version']!=1 or spec['features']!=list(FEATURES)
            or spec['policies']!=list(POLICIES) or spec['target']!=ALPHA):
        raise ValueError('different estimator')
    for name,n in (('motion',11),('camera',18)):
        w = spec['weights'][name]
        for field in ('mean','sd','coef'):
            v = np.asarray(w[field],float)
            if v.shape!=(n,) or not np.isfinite(v).all() or (field=='sd' and np.any(v<=0.)):
                raise ValueError('invalid coefficients')
        if not np.isfinite(float(w['intercept'])):
            raise ValueError('invalid intercept')
    for method in METHODS:
        cut = spec['cuts'][method]
        if not np.isfinite([cut['short'],cut['wide']]).all() or cut['short']>cut['wide']:
            raise ValueError('invalid cuts')
    return spec


def build(folder):
    weights = train(folder)
    _,x,ns,_ = data(folder,'cal')
    cuts = {name:thresholds(v,ns) for name,(v,_) in scores(x,weights).items()}
    return validate(dict(version=1,features=list(FEATURES),policies=list(POLICIES),
                         target=ALPHA,weights=weights,cuts=cuts))


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec
