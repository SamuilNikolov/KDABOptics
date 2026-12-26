"""Fit separate models by observed sign and calibrate on independent histories."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

import numpy as np

from .age_classifier import METHODS,MODELS,features,batch
from .age_evidence import KEYS
from .age_evidence_cache import load,validate


def stumps(x,y,rounds=32):
    """Fixed-depth additive logistic trees with quantile cuts and leaf shrinkage."""
    cuts = np.quantile(x,np.arange(1,16)/16.,axis=0)
    m = x.shape[1]
    bins = np.array([np.searchsorted(cuts[:,j],x[:,j],side='left')+16*j
                     for j in range(m)]).T.ravel()
    def hist(values):
        return np.bincount(bins,weights=np.repeat(values,m),minlength=m*16).reshape(m,16)
    counts = np.cumsum(hist(np.ones(len(y))),axis=1)[:,:-1]
    valid = (counts>=32)&(counts<=len(y)-32)
    f = np.zeros(len(y))
    trees = []
    for _ in range(rounds):
        p = 1./(1.+np.exp(-f))
        g,w = y-p,p*(1.-p)
        left = np.cumsum(hist(g),axis=1)[:,:-1]
        mass = np.cumsum(hist(w),axis=1)[:,:-1]
        right = g.sum()-left
        l,r = left/(mass+5.),right/(w.sum()-mass+5.)
        gain = np.where(valid,left*l+right*r,-np.inf)
        if gain.max()<=0.:
            break
        j,i = np.unravel_index(np.argmax(gain),gain.shape)
        cut = float(cuts[i,j])
        a,b = .18*float(l[j,i]),.18*float(r[j,i])
        f += np.where(x[:,j]<=cut,a,b)
        trees.append([int(j),cut,a,b])
    return trees


def model(pairs,name):
    if name not in MODELS or len(pairs)<50:
        raise ValueError('too few matched examples or unknown model')
    age,spatial = (np.stack([features(x,name!='motion') for x in arm])
                   for arm in zip(*pairs,strict=True))
    scale = np.maximum(.10,np.std(np.vstack((age,spatial)),axis=0))
    a,b = (np.clip(x/scale,-4.,4.) for x in (age,spatial))
    x = np.vstack((a,b))
    y = np.repeat([0.,1.],len(a))
    spec = dict(scale=scale.tolist(),pairs=len(a))
    if name=='boost':
        return dict(spec,trees=stumps(x,y))
    if name=='contrast':
        # A regularized discriminant. Pool within-class covariance with
        # the covariance of paired differences to reduce shared variation.
        residual = np.vstack((a-a.mean(axis=0),b-b.mean(axis=0)))
        diff = b-a
        centered = diff-diff.mean(axis=0)
        cov = (.5*residual.T@residual+.5*centered.T@centered)/len(x)
        beta = np.linalg.solve(cov+.2*np.eye(x.shape[1]),diff.mean(axis=0))
        return dict(spec,weights=beta.tolist(),intercept=float(-x.mean(axis=0)@beta))
    design = np.column_stack((x,np.ones(len(x))))
    penalty = .012*len(y)*np.eye(design.shape[1])
    penalty[-1,-1] = 0.
    beta = np.zeros(design.shape[1])
    for _ in range(40):
        p = 1./(1.+np.exp(-np.clip(design@beta,-32.,32.)))
        step = np.linalg.solve((design.T*(p*(1.-p)))@design+penalty,design.T@(y-p)-penalty@beta)
        beta += step
        if np.max(abs(step))<1.e-8:
            break
    return dict(spec,weights=beta[:-1].tolist(),intercept=float(beta[-1]))


def train(fit,tune):
    validate(fit,'fit')
    validate(tune,'tune')
    groups = defaultdict(list)
    for row in fit:
        a,b = (row['observed'][k] for k in ('age','spatial'))
        if (row['eligible']['age'] and row['eligible']['spatial']
                and a['sign']==b['sign']==(-1 if row['direction']=='onset' else 1)):
            groups[a['sign']].append((a,b))
    models = {str(s):{m:model(groups[s],m) for m in MODELS} for s in (-1,1)}
    spec = dict(version=1,keys=list(KEYS),models=models)
    # Group all signs, conditions, both horizons and ordinary controls
    # sharing one timing seed and recording. Quiet histories count too.
    records = defaultdict(list)
    for row in tune:
        dest = records[row['seed'],row['name']]
        dest.extend(row['observed'][k] for k in ('age','control') if row['observed'][k])
    scores = batch([x for group in records.values() for x in group],spec)
    maxima = np.zeros((len(records),len(METHODS)))
    index = 0
    for i,values in enumerate(records.values()):
        if values:
            maxima[i] = np.maximum(0.,scores[index:index+len(values)].max(axis=0))
        index += len(values)
    spec['histories'] = len(maxima)
    limits = dict(nominal=dict.fromkeys(METHODS,1.e-7))
    for level,quantile in [('screen',.95),('strict',.98)]:
        cut = math.ceil((len(maxima)+1)*quantile)-1
        limits[level] = dict(zip(METHODS,np.maximum(1.e-7,np.sort(maxima,axis=0)[cut]).tolist(),strict=True))
    return dict(spec,thresholds=limits)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    spec = train(*(load(args.folder/f'evidence_{k}.gz',k) for k in ('fit','tune')))
    with args.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,indent=2,allow_nan=False)
        f.write('\n')
    print({k:v['fusion']['pairs'] for k,v in spec['models'].items()},spec['thresholds'])
