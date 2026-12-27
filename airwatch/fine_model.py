"""Candidate screens for synthetic tracks with a separate position measurement clock."""
import json
from pathlib import Path

import numpy as np

from .fine_trials import CASES,SETS,SIGNS,read
from .revision_trials import clips
from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan import FIELDS
from .split_scan_model import owners,prepare
from .split_scan_trials import META

FIT = 24
ALPHA = .02
NORMAL = ('ms50','ms100','rounded','drift','outage')
MODES = ('tag','union')
METHODS = ('single','z','scatter','motion','camera')
MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/fine.json'


def gather(folder,part):
    if part not in ('fit','cal','test'):
        raise ValueError('invalid partition')
    split = 'test' if part=='test' else 'dev'
    role,start,n = SETS[split]
    samples,labels = [],[]
    for r in read(folder,split):
        if split=='dev' and (r['seed']<start+FIT)!=(part=='fit'):
            continue
        if not start<=r['seed']<start+n or r['name'] not in clips(role):
            raise ValueError('wrong role')
        for s in SIGNS:
            samples.append(r['arms'][s])
            labels.append(s*r['size'])
    seeds = {'fit':FIT,'cal':n-FIT,'test':n}[part]
    if len(samples)!=seeds*len(clips(role))*len(CASES)*3:
        raise ValueError('incomplete partition')
    lengths = np.array(list(map(len,samples)))
    return np.concatenate(samples),lengths,np.repeat(labels,lengths)


def features(x):
    active,simple,_,bank,full = prepare(x)
    # Omit pre/post counts. No decision times, episode identifiers or tag types.
    return active,simple,dict(motion=np.delete(bank,[9,10],axis=1),
                              camera=np.delete(full,[9,10],axis=1))


def train(folder):
    a,lengths,truth = gather(folder,'fit')
    x = a[:,len(META):]
    active,_,data = features(x)
    i = owners(lengths)//3%len(CASES)
    fit = active & np.isin(np.array(CASES)[i],NORMAL)
    d = x[:,FIELDS.index('distance')]
    hit = ((a[:,META.index('early')]==0.) & (a[:,META.index('verified')]>0.)
           & (d*truth>0.) & (abs(d-truth)<=5.))
    return {k:logistic(v[fit],hit[fit].astype(float)) for k,v in data.items()}


def scores(x,weights):
    valid,simple,data = features(x)
    z = x[:,FIELDS.index('z')].astype(float)
    noise = x[:,FIELDS.index('scatter')].astype(float)
    values = dict(single=np.where(simple,z,-np.inf),z=z,scatter=z/np.sqrt(1.+noise))
    values.update({k:probability(v,weights[k]) for k,v in data.items()})
    return {k:np.where(valid,v,-np.inf) for k,v in values.items()}


def thresholds(values,lengths):
    # Reduce within a history before reducing within a matched set of clocks.
    peak = np.full(len(lengths),-np.inf)
    np.maximum.at(peak,owners(lengths),values)
    controls = peak[::3].reshape(-1,len(CASES))
    rank = int(np.ceil((len(controls)+1)*(1.-ALPHA)))
    if rank>len(controls):
        raise ValueError('too few controls')
    out = {}
    for mode,group in zip(MODES,(('ms50',),NORMAL),strict=True):
        worst = controls[:,[CASES.index(case) for case in group]].max(axis=1)
        cut = float(np.sort(worst)[rank-1])
        if not np.isfinite(cut):
            raise ValueError('insufficient control responses')
        out[mode] = cut
    return out


def validate(spec):
    if (spec['version']!=1 or spec['fields']!=list(FIELDS) or spec['target']!=ALPHA
            or spec['contexts']!=list(NORMAL)):
        raise ValueError('different model schema')
    for method,n in (('motion',19),('camera',28)):
        w = spec['weights'][method]
        for name in ('mean','sd','coef'):
            v = np.asarray(w[name],float)
            if v.shape!=(n,) or not np.isfinite(v).all() or (name=='sd' and np.any(v<=0.)):
                raise ValueError('invalid weights')
        if not np.isfinite(float(w['intercept'])):
            raise ValueError('invalid intercept')
    for method in METHODS:
        cuts = [float(spec['cut'][method][k]) for k in MODES]
        if not np.isfinite(cuts).all() or cuts[1]<cuts[0]:
            raise ValueError('invalid cut')
    return spec


def build(folder):
    weights = train(folder)
    a,lengths,_ = gather(folder,'cal')
    cuts = {k:thresholds(v,lengths) for k,v in scores(a[:,len(META):],weights).items()}
    return validate(dict(version=1,fields=list(FIELDS),target=ALPHA,contexts=list(NORMAL),
                         weights=weights,cut=cuts))


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,indent=2,allow_nan=False)
        f.write('\n')
    return spec


def select(rows,spec,method,mode):
    """Return the first passing fit at this release, in archived precision."""
    validate(spec)
    if method not in METHODS or mode not in MODES:
        raise ValueError('unknown screen')
    if not rows:
        return None
    x = np.array([[r[k] for k in FIELDS] for r in rows],dtype='<f4')
    values = scores(x,spec['weights'])[method]
    cut = spec['cut'][method][mode]
    hits = np.flatnonzero(values>cut)
    if not len(hits):
        return None
    i = hits[0]
    return dict(along_m=float(x[i,FIELDS.index('distance')]),score=float(values[i]),
                threshold=cut,method=method,mode=mode)
