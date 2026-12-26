"""Matched classification and unconditional coverage for the age challenge."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from .age_profile import METHODS,contrasts
from .matched_age_trials import SPLITS,ARMS,read
from .receiver_results import save
from .revision_trials import clips
from .speed_gate_train import logistic,probability


def measure(e,j):
    if e is None or e['first']['estimate']>=0.:
        return None
    return contrasts(e['first'],e['updates'][j],e['audit'])


def records(source):
    for r in source:
        for j in (0,2):
            out = {}
            for name,e in r['events'].items():
                scores = measure(e,j)
                out[name] = dict(values=scores,qualified=bool(scores and e['verified'] and not e['early']))
            yield dict(seed=r['seed'],name=r['name'],case=r['case'],horizon=3.5 if j else 0.,out=out)


def vector(scores):
    x = np.array([scores[m] for m in METHODS])
    return np.arcsinh(x)


def train(rows):
    start,count = SPLITS['train']
    data = []
    for r in rows:
        if not start<=r['seed']<start+count or r['name'] not in clips('train'):
            raise ValueError('development data only')
        age,step = (r['out'][name] for name in ('age','spatial'))
        if age['qualified'] and step['qualified']:
            data.extend((vector(age['values']),vector(step['values'])))
    if len(data)<40:
        raise ValueError('too few development pairs')
    return dict(inputs=list(METHODS),model=logistic(np.stack(data),np.arange(len(data))%2))


def predict(values,spec):
    if spec['inputs']!=list(METHODS):
        raise ValueError('invalid feature order')
    return dict(**values,learned=float(probability(vector(values),spec['model']))-.5)


def compare(row,spec,target):
    age = row['out']['age']
    shift = row['out'][target]
    both = age['qualified'] and shift['qualified']
    def score(a):
        return predict(a['values'],spec) if a['values'] is not None else dict.fromkeys((*METHODS,'learned'),0.)
    age_scores,shift_scores = score(age),score(shift)
    for method,v in age_scores.items():
        u = shift_scores[method]
        # A tie abstains. The hard rule counts an abstention as a negative
        # for both classes. Conditional balanced accuracy then equals 50%
        # when a rule always abstains.
        a,b = int(v>1.e-7),int(u>1.e-7)
        yield method,dict(n=1,age_response=int(age['values'] is not None),
                          spatial_response=int(shift['values'] is not None),
                          spatial_valid=int(shift['qualified']),age_called=a,
                          spatial_called=b*int(shift['qualified']),pairs=int(both),
                          fp=a*int(both),tp=b*int(both),
                          rank=int(both)*(1. if u-v>1.e-7 else .5 if abs(u-v)<=1.e-7 else 0.))


def ratio(numer,denom):
    x,y = np.asarray(numer,float),np.asarray(denom,float)
    if len(x)<2 or not y.sum():
        return '',''
    mu = x.sum()/y.sum()
    # Ratio influence function. Each cluster contains all clips for a seed.
    influence = (x-mu*y)/y.mean()
    return round(float(mu*100.),4),round(float(influence.std(ddof=1)*100./np.sqrt(len(x))),4)


def summarize(rows,spec):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
    for r in rows:
        for target in ARMS[1:]:
            for method,result in compare(r,spec,target):
                dest = groups[r['case'],r['horizon'],target,method][r['seed']]
                for key,value in result.items():
                    dest[key] += value
    first,count = SPLITS['test']
    for (case,h,target,method),group in sorted(groups.items()):
        if set(group)!=set(range(first,first+count)) or any(
                x['n']!=len(clips('test')) for x in group.values()):
            raise ValueError('incomplete evaluation')
        values = {k:np.array([x[k] for x in group.values()]) for k in next(iter(group.values()))}
        row = dict(case=case,horizon_s=h,target=target,method=method,seeds=count)
        row.update({k:int(v.sum()) for k,v in values.items() if k!='rank'})
        pairs = values['pairs']
        row['balanced_pct'],row['balanced_se_pp'] = ratio((pairs+values['tp']-values['fp'])/2.,pairs)
        row['rank_pct'],row['rank_se_pp'] = ratio(values['rank'],pairs)
        row['net_pp'],row['net_se_pp'] = ratio(values['spatial_called']-values['age_called'],values['n'])
        yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--coefficients',type=Path)
    a = p.parse_args()
    spec = train(records(read(a.folder,'train')))
    save(a.out,summarize(records(read(a.folder,'test')),spec))
    if a.coefficients:
        with a.coefficients.open('x',encoding='utf8',newline='\n') as f:
            json.dump(spec,f,indent=2,allow_nan=False)
            f.write('\n')
