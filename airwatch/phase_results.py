"""Prequential timing gates with separate train, cutoff and evaluation sets."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .phase import FEATURES,features,evidence,check,load
from .phase_trials import SETS,CASES,COLUMNS,SIGNS,design,decode,plan,clips
from .receipt_switch_results import assess
from .receipt_switch_stream import CALIBRATION
from .receiver_results import save
from .speed_gate_train import logistic
from .split_scan_model import owners

QUIET = ('normal','drift','missed','renewal','wander')
POSITIVE = ('queue','queue_drift','clear','renewal_queue','wander_queue','missed_queue')


def read(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed experiment')
    role,start,n = SETS[split]
    seeds = range(start,start+n)
    rows = [decode(folder/f'{seed}.gz',seed,role) for seed in seeds]
    x,lengths = (np.concatenate(a) for a in zip(*rows,strict=True))
    case = np.tile(np.repeat(CASES,3),len(clips(role))*n)
    seed = np.repeat(np.arange(start,start+n),len(clips(role))*len(CASES)*3)
    sizes = np.repeat([design(split,i)[0] for i in seeds],len(clips(role))*len(CASES))
    if len(lengths)!=len(case) or len(x)!=lengths.sum():
        raise ValueError('incomplete trial')
    return x,lengths.astype(np.int64),case,seed,sizes[:,None]*np.array(SIGNS)


def inputs(x,model):
    # All methods receive only the anonymized intervals or the frozen
    # timing statistic, never the optical output or response metadata.
    v = features(x[:,len(COLUMNS):])
    use = v[:,FEATURES.index('short')]>0.
    return dict(evidence(v,model),stable=np.where(use,v[:,1],-np.inf),
                joint=x[:,COLUMNS.index('joint')].astype(float))


def calibrate(folder):
    x,lengths,case,seed,_ = read(folder,'dev')
    index = owners(lengths)
    fit = seed<SETS['dev'][1]+24
    valid = (fit & np.isin(case,QUIET+POSITIVE))[index]
    v = features(x[valid,len(COLUMNS):])
    ok = v[:,FEATURES.index('short')]>0.
    model = logistic(v[ok],np.isin(case[index[valid]],POSITIVE)[ok].astype(float))
    cuts,regular = {},{}
    for name,score in inputs(x,model).items():
        peak = np.full(len(lengths),-np.inf)
        np.maximum.at(peak,index,score)
        for labels,out in ((QUIET,cuts),(QUIET[:3],regular)):
            values = np.sort(peak[~fit & np.isin(case,labels)])
            rank = int(np.ceil(.98*(len(values)+1)))
            out[name] = float(values[rank-1])
            if not np.isfinite(out[name]):
                raise ValueError('not enough calibration histories')
    return check(dict(version=1,features=list(FEATURES),model=model,cuts=cuts,regular=regular))


def policies(x,spec):
    joint = json.loads(CALIBRATION.read_text())['cuts']['joint']
    timing = inputs(x,spec['model'])
    ref,both,blend = x[:,3:6].T
    out = dict(reference=ref,both=both,blend=blend)
    for method,source in (('both',both),('blend',blend)):
        out['original_'+method] = np.where(timing['joint']>joint,source,ref)
        for name,score in timing.items():
            out[name+'_'+method] = np.where(score>spec['cuts'][name],source,ref)
            if name in ('learned','reset'):
                out['regular_'+name+'_'+method] = np.where(score>spec['regular'][name],source,ref)
    return out


def report(folder,spec,split='test'):
    x,lengths,case,_,truth = read(folder,split)
    results = {k:assess(x,lengths,v,truth) for k,v in policies(x,spec).items()}
    blocks = SETS[split][2]//12
    for label in ('all',*CASES):
        mask = case[::3]==label if label!='all' else np.ones(len(truth),bool)
        for size in ('all',*sorted(set(truth[:,1]))):
            chosen = mask if size=='all' else mask & (truth[:,1]==size)
            scores = {k:{f:v[chosen].reshape(blocks,-1).sum(axis=1) for f,v in values.items()}
                      for k,values in results.items()}
            for method,stats in scores.items():
                out = dict(case=label,size_m=size,method=method,blocks=blocks)
                out.update({f:int(v.sum()) for f,v in stats.items()})
                for name in ('false','within5','by6'):
                    den = stats['controls' if name=='false' else 'n']
                    out[name+'_pct'],out[name+'_se'] = ratio(stats[name],den)
                    for base in ('reference','original_both','joint_both','stable_both'):
                        out[name+'_'+base+'_pp'],out[name+'_'+base+'_se'] = ratio(
                            stats[name]-scores[base][name],den)
                yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--train',type=Path)
    g.add_argument('--evaluate',type=Path)
    a = p.parse_args()
    if a.train:
        spec = calibrate(a.folder)
        with a.train.open('x',encoding='utf8',newline='\n') as f:
            json.dump(spec,f,indent=2,allow_nan=False)
            f.write('\n')
        save(a.out,report(a.folder,spec,'dev'))
    else:
        save(a.out,report(a.folder,load(a.evaluate)))
