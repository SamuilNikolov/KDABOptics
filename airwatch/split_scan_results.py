"""Measure first decisions including silent histories, pre-onset and wrong signs."""
import argparse
from pathlib import Path

import numpy as np

from .age_results import ratio
from .receiver_results import save
from .revision_trials import clips
from .split_scan import FIELDS
from .split_scan_model import LEVELS,train,calibrate,gather,scores,first_pass
from .split_scan_trials import CASES,META,SETS,SIZES,OFFSETS,design


def evaluate(a,lengths,truth,idx,reference=False):
    if len(idx)!=len(lengths) or len(idx)%3 or np.any(idx<0) or np.any(idx>len(a)):
        raise ValueError('invalid history index')
    rows = np.vstack((a,np.zeros((1,a.shape[1]))))[idx].reshape(-1,3,a.shape[1])
    target = np.append(truth,0.)[idx].reshape(-1,3)[:,1:]
    present = idx.reshape(-1,3)<len(a)
    false,active = present[:,0],present[:,1:]
    shifted = rows[:,1:]
    early = active & (shifted[:,:,META.index('early')]>0.)
    verified = shifted[:,:,META.index('verified')]>0.
    eligible = active & ~early & verified
    j = META.index('ref_distance') if reference else len(META)+FIELDS.index('distance')
    d = shifted[:,:,j]
    lag = shifted[:,:,META.index('decision')]
    double = shifted[:,:,len(META)+FIELDS.index('extra')]>0.
    signed = eligible & (d*target>0.)
    strict = signed & ~false[:,None]
    error = abs(d-target)
    hit = strict & (error<=5.)
    def count(x):
        return x.sum(axis=1)
    return dict(controls=np.ones(len(false)),false=false,n=np.full(len(false),2.),response=count(active),
                early=count(early),unverified=count(active & ~verified & ~early),
                wrong=count(eligible & ~signed),eligible=count(eligible),signed=count(signed),
                paired=count(strict),within5=count(hit),by6=count(hit & (lag<=6.)),
                two_hits=np.zeros(len(false)) if reference else count(hit & double),
                error=np.where(eligible,error,0.).sum(axis=1))


def slices(split):
    role,start,n = SETS[split]
    cases = np.tile(CASES,len(clips(role))*n)
    yield 'all','all','all',np.ones(len(cases),bool)
    for case in CASES:
        yield case,'all','all',cases==case
    if split=='test':
        size,offset = np.repeat([design(split,i,'') for i in range(start,start+n)],
                                len(clips(role))*len(CASES),axis=0).T
        for m in SIZES:
            yield 'all',m,'all',size==m
        for dt in OFFSETS:
            yield 'all','all',dt,offset==dt
        for m in SIZES:
            for dt in OFFSETS:
                yield 'all',m,dt,(size==m)&(offset==dt)


def summary(records,thresholds,split,compare_parent=False,*,layout=None):
    if layout is None:
        layout = SETS[split][2]//(12 if split=='test' else 1),slices(split)
    blocks,subsets = layout
    for case,size,offset,mask in subsets:
        values = {key:{k:v[mask].reshape(blocks,-1).sum(axis=1) for k,v in data.items()}
                  for key,data in records.items()}
        for (method,alpha),totals in values.items():
            baseline = ('one',alpha) if alpha else ('reference',0.)
            if compare_parent:
                baseline = (method.removeprefix('repeat_'),alpha)
            ref = values[baseline]
            out = dict(case=case,size_m=size,offset_s=offset,method=method,control_target=alpha,
                       cut=thresholds.get((method,alpha),''),blocks=blocks)
            out.update({k:int(v.sum()) for k,v in totals.items() if k!='error'})
            out['mae_m'] = (round(float(totals['error'].sum())/out['eligible'],4)
                            if out['eligible'] else '')
            for name in ('false','paired','within5'):
                denom = totals['controls' if name=='false' else 'n']
                out[name+'_pct'],out[name+'_se'] = ratio(totals[name],denom)
                out[name+'_delta_pp'],out[name+'_delta_se'] = ratio(totals[name]-ref[name],denom)
                for label,other in (('legacy',('reference',0.)),('motion',('kinematic',alpha))):
                    alt = values[other] if alpha else ref
                    out[name+'_'+label+'_pp'],out[name+'_'+label+'_se'] = ratio(
                        totals[name]-alt[name],denom)
            yield out


def results(folder,split):
    weights = train(folder)
    thresholds = calibrate(folder,weights)
    a,lengths,truth = gather(folder,split)
    idx = first_pass(a[:,META.index('reference')],lengths,.5)
    records = {('reference',0.):evaluate(a,lengths,truth,idx,True)}
    for method,x in scores(a[:,len(META):],weights).items():
        for alpha in LEVELS:
            idx = first_pass(x,lengths,thresholds[method,alpha])
            records[method,alpha] = evaluate(a,lengths,truth,idx)
    yield from summary(records,thresholds,split)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=('test','tune'),required=True)
    a = p.parse_args()
    save(a.out,results(a.folder,a.split))
