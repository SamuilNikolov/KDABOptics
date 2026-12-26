"""Train on Speed development tapes only. Reserve the final nine seeds for calibration."""
import argparse
import json
from pathlib import Path

import numpy as np

from .forward_report import COLUMNS
from .forward_run import outcome,VIEWS
from .speed_gate import FEATURES,features,probability
from .velocity_tapes import read,SPLITS

FIRST,N = SPLITS['train']
CUT = FIRST+18


def logistic(x,y):
    if x.ndim!=2 or len(y)!=len(x) or set(np.unique(y))!={0.,1.}:
        raise ValueError('expected both classes in training examples')
    mean,sd = x.mean(axis=0),np.maximum(x.std(axis=0),.05)
    data = np.column_stack((np.ones(len(y)),np.clip((x-mean)/sd,-4.,4.)))
    reg = .006*len(y)*np.eye(data.shape[1])
    reg[0,0] = 0.
    beta = np.zeros(data.shape[1])
    for _ in range(40):
        p = 1./(1.+np.exp(-np.clip(data@beta,-30.,30.)))
        step = np.linalg.solve((data.T*(p*(1.-p)))@data+reg,data.T@(p-y)+reg@beta)
        beta -= step
        if np.max(np.abs(step))<1e-8:
            break
    return dict(mean=mean.tolist(),sd=sd.tolist(),coef=beta[1:].tolist(),
                intercept=float(beta[0]),n=len(y),positives=int(y.sum()))


def examples(r):
    if r['role']!='train' or not FIRST<=r['seed']<FIRST+N or r['name'] in VIEWS:
        raise ValueError('only development clips and training seeds are allowed')
    for sign,event in r['arms'].items():
        if event is None or not event['verified']:
            continue
        # The first and +3.5 s updates use the exact same storage precision
        # and observable feature recipe as the bounded study.
        for sample in outcome(event):
            columns = dict(zip(COLUMNS,sample.astype(float),strict=True))
            truth = 0. if event['early'] else int(sign)*r['size']
            def accurate(value):
                return abs(value-truth)<=5.
            utility = int(accurate(columns['combined']))-int(accurate(columns['raw']))
            yield features(columns),float(r['case'] in ('velocity','drift')),utility


def train(records):
    rows,calibration = [],[]
    for r in records:
        samples = list(examples(r))
        if r['seed']<CUT:
            rows.extend(samples)
        elif r['case'] in ('step','recovery') and samples:
            calibration.append(np.stack([x for x,_,_ in samples]))
    x,fault,utility = (np.asarray(v) for v in zip(*rows,strict=True))
    fault_model = logistic(x,fault)
    # A separate question: when one method wins the 5 m comparison, which?
    decisive = utility!=0
    benefit = logistic(x[decisive],(utility[decisive]>0.).astype(float))
    if len(calibration)<40:
        raise ValueError('too few active timing histories')
    risks = [np.max(probability(a,fault_model)) for a in calibration]
    threshold = float(np.quantile(risks,.97,method='higher'))
    return dict(version=1,features=list(FEATURES),fault=fault_model,benefit=benefit,
                threshold=threshold,calibration_histories=len(calibration),
                train_seeds=[FIRST,CUT-1],calibration_seeds=[CUT,FIRST+N-1])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('speed',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    spec = train(read(args.speed,'train'))
    with args.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    print('Training rows',spec['fault']['n'],'decisive rows',spec['benefit']['n'],
          'calibration histories',spec['calibration_histories'],'threshold',spec['threshold'])
