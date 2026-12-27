"""Paired mixed-delay camera evaluation, keeping misses and false responses."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .receipt_switch_policy import evidence,fit,pick
from .receipt_switch_trials import SETS,CASES,COLUMNS,SIGNS,decode,plan,design
from .receiver_results import save
from .revision_trials import clips
from .split_scan_model import owners,first_pass


def load(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('experiment mismatch')
    role,start,n = SETS[split]
    batches = [decode(folder/f'{seed}.gz',seed,role) for seed in range(start,start+n)]
    x,lengths = (np.concatenate(v) for v in zip(*batches,strict=True))
    case = np.tile(np.repeat(CASES,3),len(clips(role))*n)
    seed = np.repeat(np.arange(start,start+n),len(clips(role))*len(CASES)*3)
    sizes = np.repeat([design(split,i)[0] for i in range(start,start+n)],len(clips(role))*len(CASES))
    truth = sizes[:,None]*np.array(SIGNS)
    if len(lengths)!=len(case):
        raise ValueError('incomplete histories')
    # Checkpoint counts are per-history uint16. Across many checkpoints
    # the total number of candidates exceeds that range.
    return x,lengths.astype(np.int64),case,seed,truth


def calibrate(folder):
    x,lengths,case,seed,_ = load(folder,'dev')
    index = owners(lengths)
    use = seed<SETS['dev'][1]+12
    # The timing-only classifier sees prefix examples in which at least
    # one optical method responds. Training does not label the precise
    # instant the queue starts. Some prefixes precede the simulated switch.
    is_queue = np.isin(case,('queue','queue_drift','clear','renewal_queue','wander_queue','missed_queue'))
    valid = (use & ~np.isin(case,('state_age','alias')))[index]
    model = fit(x[valid,6:],is_queue[index[valid]])
    calibration = ~use & np.isin(case,('normal','drift','missed'))
    cuts = {}
    for rule,z in evidence(x[:,6:],model).items():
        peak = np.full(len(case),-np.inf)
        np.maximum.at(peak,index,z)
        observed = np.sort(peak[calibration])
        rank = int(np.ceil((len(observed)+1)*.98))
        cuts[rule] = float(observed[rank-1])
    if not all(np.isfinite(t) for t in cuts.values()):
        raise ValueError('insufficient development examples')
    return dict(model=model,cuts=cuts)


def assess(x,lengths,values,truth):
    j = first_pass(abs(values),lengths,0.)
    active = j.reshape(-1,3)<len(x)
    false = active[:,0]
    verified = np.append(x[:,COLUMNS.index('verified')],0.)[j].reshape(-1,3)[:,1:]>0.
    early = np.append(x[:,COLUMNS.index('early')],0.)[j].reshape(-1,3)[:,1:]>0.
    time = np.append(x[:,COLUMNS.index('delay')],0.)[j].reshape(-1,3)[:,1:]
    d = np.append(values,0.)[j].reshape(-1,3)[:,1:]
    good = active[:,1:] & ~early & verified
    signed = good & (d*truth[:,1:]>0.)
    paired = signed & ~false[:,None]
    hit = paired & (abs(d-truth[:,1:])<=5.)
    return dict(n=np.full(len(false),2),controls=np.ones(len(false)),false=false,
                response=active[:,1:].sum(axis=1),early=early.sum(axis=1),
                wrong=(good & ~signed).sum(axis=1),signed=signed.sum(axis=1),
                paired=paired.sum(axis=1),within5=hit.sum(axis=1),by6=(hit & (time<=6.)).sum(axis=1))


def summary(folder,spec,split):
    x,lengths,case,seed,truth = load(folder,split)
    bank = pick(x[:,6:],x[:,3:6],spec)
    counts = {k:assess(x,lengths,v,truth) for k,v in bank.items()}
    blocks = SETS[split][2]//12
    for label in ('all',*CASES):
        mask = case[::3]==label if label!='all' else np.ones(len(truth),bool)
        for size in ('all',15,25,40,60):
            chosen = mask if size=='all' else mask & (truth[:,1]==size)
            sums = {k:{f:v[chosen].reshape(blocks,-1).sum(axis=1) for f,v in totals.items()}
                    for k,totals in counts.items()}
            for method,totals in sums.items():
                out = dict(case=label,size_m=size,method=method,blocks=blocks)
                out.update({f:int(v.sum()) for f,v in totals.items()})
                for f in ('false','paired','within5'):
                    den = totals['controls' if f=='false' else 'n']
                    out[f+'_pct'],out[f+'_se'] = ratio(totals[f],den)
                    for base in ('reference','both','blend'):
                        out[f+'_'+base+'_pp'],out[f+'_'+base+'_se'] = ratio(totals[f]-sums[base][f],den)
                yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=SETS,required=True)
    p.add_argument('--save-model',type=Path)
    a = p.parse_args()
    spec = calibrate(a.folder)
    if a.save_model:
        with a.save_model.open('x',encoding='utf8',newline='\n') as f:
            json.dump(spec,f,indent=2,allow_nan=False)
            f.write('\n')
    save(a.out,summary(a.folder,spec,a.split))
