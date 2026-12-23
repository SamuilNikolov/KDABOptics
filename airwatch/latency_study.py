"""Train linear and randomized nonlinear classifiers on causal change features."""
import argparse
from collections import defaultdict
import csv
import gzip
from hashlib import sha256
import json
from math import floor
from pathlib import Path
from statistics import median

import numpy as np

from .latency_bank import FEATURES,PROFILES,RULES,SHIFTS
from .freshness_trials import clips

# Intentional separation: only the numerical features reach the model.
IMAGE = {13,14,15,16,17,18}


def batches(folder,first,count):
    expected = {(n,p) for n in clips() for p in PROFILES}
    design = json.loads((folder/'design.json').read_text())
    if (tuple(design['features'])!=FEATURES or tuple(design['rules'])!=RULES or
            design['clips']!=clips()):
        raise ValueError('wrong inputs')
    lines = (folder/'batches.jsonl').read_bytes().split(b'\n')
    # Only consume receipts committed before the last newline of a live run.
    receipts = {r['seed']:r for r in map(json.loads,lines[:-1])}
    for i in range(first,first+count):
        data = gzip.decompress((folder/f'{i:07d}.gz').read_bytes())
        if sha256(data).hexdigest()!=receipts[i]['sha256']:
            raise ValueError('batch digest')
        seen = set()
        for line in data.splitlines():
            r = json.loads(line)
            k = r['clip'],r['profile']
            if (k in seen or k not in expected or i!=r['seed'] or
                    set(map(int,r['rows']))!=set(SHIFTS)):
                raise ValueError('wrong matching')
            seen.add(k)
            yield r
        if seen!=expected:
            raise ValueError('incomplete block')


def vectorize(values,with_image):
    a = np.asarray(values,dtype=float)
    if a.ndim!=2 or a.shape[1]!=len(FEATURES):
        raise ValueError('wrong feature layout')
    cols = [i for i in range(len(FEATURES)) if with_image or i not in IMAGE]
    x = a[:,cols]
    # Signed and unsigned contrasts, including the lag a jump would require.
    extra = [abs(a[:,0]),abs(a[:,1]),abs(a[:,4]),a[:,1]/a[:,3],abs(a[:,1]/a[:,3]),
             abs(a[:,0])-a[:,5],a[:,4]*np.sign(a[:,1]),abs(a[:,12])]
    if with_image:
        extra.extend([a[:,14]*np.sign(a[:,1]),a[:,13]-abs(a[:,1])*a[:,15]])
    z = np.column_stack([x,*extra])
    return np.column_stack([np.nan_to_num(z,nan=0.),np.isnan(z).astype(float)])


def design(x,model):
    x = np.clip((x-model['mu'])/model['scale'],-5.,5.)
    if model['units']:
        x = np.column_stack((x,np.tanh(x@model['weights']+model['bias'])))
    return np.column_stack((x,np.ones(len(x))))


def train(records,with_image=True,units=0,seed=700):
    values,labels,weights = [],[],[]
    for rec in records:
        for s,seq in rec['rows'].items():
            for _,early,_,_,x in seq:
                values.append(x)
                labels.append(float(not early and int(s)*x[1]>0))
                weights.append((4. if int(s)==0 else 1.)/len(seq))
    x = vectorize(values,with_image)
    y,w = np.array(labels),np.array(weights)
    rng = np.random.default_rng(seed)
    model = dict(image=with_image,units=units,mu=x.mean(axis=0),scale=np.maximum(x.std(axis=0),.05),
                 weights=rng.normal(0.,1.3/np.sqrt(x.shape[1]),(x.shape[1],units)),
                 bias=rng.normal(0.,.65,units))
    z = design(x,model)
    gram = z.T@(w[:,None]*z)
    rhs = z.T@(w*y)
    ridge = np.eye(len(rhs))*max(1.,w.sum()*1.e-4)
    ridge[-1,-1] = 0.
    model['coeff'] = np.linalg.solve(gram+ridge,rhs)
    return model


def predict(model,x):
    return design(vectorize(x,model['image']),model)@model['coeff']


def calibration(records,model,rate=.01):
    if not 0<=rate<1:
        raise ValueError('invalid false indication target')
    maxima = defaultdict(list)
    for rec in records:
        seq = rec['rows']['0']
        value = max(predict(model,[r[4] for r in seq])) if seq else -np.inf
        maxima[rec['profile']].append(value)
    # A single threshold satisfies the target on every calibration profile.
    cuts = [sorted(v,reverse=True)[floor(rate*len(v))] for v in maxima.values()]
    if not cuts or not np.isfinite(max(cuts)):
        raise ValueError('no finite calibration threshold')
    return float(max(cuts))


def first(seq,models):
    result = {}
    if not seq:
        return result
    probs = {k:predict(m,[r[4] for r in seq]) for k,m in models.items()}
    for j,r in enumerate(seq):
        t,early,identity,flags,x = r
        for i,k in enumerate(RULES):
            if flags&(1<<i):
                result.setdefault(k,r)
        for k,m in models.items():
            if probs[k][j]>m['threshold']:
                result.setdefault(k,r)
                if x[13] is not None and x[13]>2.:
                    result.setdefault(k+'_image',r)
    return result


def summarize(records,models):
    totals = defaultdict(list)
    methods = [*RULES,*models,*[k+'_image' for k in models]]
    for rec in records:
        decisions = {int(s):first(seq,models) for s,seq in rec['rows'].items()}
        for s,hits in decisions.items():
            if not s:
                continue
            for method in methods:
                visual = method in ('joint','contrast') or method.endswith('_image')
                hit = hits.get(method)
                false = method in decisions[0]
                bad = bool(hit and visual and hit[2]!='verified')
                good = bool(hit and not false and not bad and not hit[1] and hit[4][1]*s>0)
                error = abs(hit[4][1]-s) if good else None
                totals[rec['profile'],s,method].append((false,bool(hit),bad,good,
                    good and error<=5.,hit[0] if good else None,error))
    for (p,s,m),points in sorted(totals.items()):
        ctrl,hit,bad,sign,ok,t,e = zip(*points)
        def med(numbers):
            a = [x for x in numbers if x is not None]
            return round(median(a),5) if a else ''
        yield dict(profile=p,shift=s,method=m,n=len(points),false=sum(ctrl),raw=sum(hit),
                   identity_failed=sum(bad),signed=sum(sign),within5=sum(ok),delay_p50=med(t),error_p50=med(e))


def run(folder,dest,start,counts,units):
    a,b,c = counts
    if min(counts)<1 or not 1<=units<=512:
        raise ValueError('expected positive split counts and 1 to 512 hidden units')
    dest.mkdir(exist_ok=False)
    models = {}
    for name,image,n in [('linear',True,0),('motion_net',False,units),('image_net',True,units)]:
        model = train(batches(folder,start,a),image,n)
        model['threshold'] = calibration(batches(folder,start+a,b),model)
        if not np.isfinite(model['threshold']):
            raise ValueError('no finite threshold')
        models[name] = model
        print(name,round(model['threshold'],5),flush=True)
    rows = list(summarize(batches(folder,start+a+b,c),models))
    info = dict(start=start,counts=counts,units=units,thresholds={k:v['threshold'] for k,v in models.items()},
                features=FEATURES,models=models)
    (dest/'models.json').write_text(json.dumps(info,default=lambda x:x.tolist(),allow_nan=False)+'\n',encoding='utf8')
    with (dest/'summary.csv').open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--start',type=int,default=10000)
    parser.add_argument('--counts',nargs=3,type=int,default=[12,8,8])
    parser.add_argument('--units',type=int,default=64)
    a = parser.parse_args()
    run(a.bank,a.dest,a.start,a.counts,a.units)
