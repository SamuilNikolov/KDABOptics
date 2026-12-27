"""Measure paired distance error while keeping all first decisions unchanged."""
import argparse
from pathlib import Path

import numpy as np

from .age_results import ratio
from .distance_fixed import METHODS,blend,estimates,load,frozen
from .distance_followup import SOURCES,EDGES,SIGNS,N,read,clips
from .receiver_results import save
from .split_scan_model import first_pass
from .split_scan_trials import META


def score(rows,truth,spec,detector):
    lengths = np.array([len(r) for r in rows])
    all_rows = np.concatenate(rows)
    x = all_rows[:,len(META):]
    s,cut = blend(x,detector)
    index = first_pass(s,lengths,cut)
    active = index<len(x)
    first = np.vstack((all_rows,np.zeros((1,all_rows.shape[1]))))[index]
    shifted = active.reshape(-1,3)[:,1:]
    false = active.reshape(-1,3)[:,0]
    verified = first[:,META.index('verified')].reshape(-1,3)[:,1:]>0.
    early = first[:,META.index('early')].reshape(-1,3)[:,1:]>0.
    delay = first[:,META.index('decision')].reshape(-1,3)[:,1:]
    eligible = shifted & verified & ~early
    target = truth[:,None]*np.array(SIGNS[1:])
    predictions,_ = estimates(x[index[active]],spec)
    records = {}
    for name in METHODS:
        a = np.zeros(len(active))
        a[active] = predictions[name]
        d = a.reshape(-1,3)[:,1:]
        signed = eligible & (d*target>0.)
        paired = signed & ~false[:,None]
        error = abs(d-target)
        hit = paired & (error<=5.)
        if name=='original':
            base,old_hit,old_error = d,hit,error
        if np.any(d*base<0.):
            raise ValueError('adjustment reversed direction')
        changed = eligible & (abs(d-base)>1e-6)
        def count(mask):
            return mask.sum(axis=1)
        records[name] = dict(n=np.full(len(d),2.),controls=np.ones(len(d)),false=false,
            response=count(shifted),eligible=count(eligible),early=count(shifted & early),
            wrong=count(eligible & ~signed),paired=count(paired),within5=count(hit),
            by6=count(hit & (delay<=6.)),gained=count(hit & ~old_hit),lost=count(old_hit & ~hit),
            adjusted=count(changed),improved=count(changed & (error<old_error)),
            worse=count(changed & (error>old_error)),
            error=np.where(eligible,error,0.).sum(axis=1))
    return records


def collect(folder):
    detector,spec = frozen(),load()
    rows,meta,bank = [],[],{}
    batch = 12*len(clips('test'))*len(SOURCES['state'].CASES)
    for family,case,size,offset,arms in read(folder):
        rows.extend(arms)
        meta.append((family,case,size,offset))
        if len(rows)==3*batch:
            truth = np.array([r[2] for r in meta[-batch:]])
            for name,fields in score(rows,truth,spec,detector).items():
                for k,v in fields.items():
                    bank.setdefault(name,{}).setdefault(k,[]).append(v)
            rows = []
    if rows or len(meta)!=batch*(N//12):
        raise ValueError('incomplete follow-up')
    results = {m:{k:np.concatenate(v) for k,v in row.items()} for m,row in bank.items()}
    return results,meta


def subsets(meta):
    f,c,size,offset = (np.asarray(v) for v in zip(*meta,strict=True))
    for family,source in SOURCES.items():
        use = f==family
        yield family,'all','all','all',use
        for case in source.CASES:
            yield family,case,'all','all',use & (c==case)
        for l,r in zip(EDGES[:-1],EDGES[1:],strict=True):
            yield family,'all',f'{l:g}-{r:g}','all',use & (size>=l) & (size<r)
        for k,group in (('before',offset<0.),('same',offset==0.),('after',offset>0.)):
            yield family,'all','all',k,use & group


def summary(bank,meta):
    blocks = N//24
    for family,case,size,offset,mask in subsets(meta):
        values = {m:{k:v[mask].reshape(blocks,-1).sum(axis=1) for k,v in r.items()}
                  for m,r in bank.items()}
        baseline = values['original']
        for method,s in values.items():
            row = dict(family=family,case=case,size_band_m=size,offset=offset,method=method,blocks=blocks)
            row.update({k:int(v.sum()) for k,v in s.items() if k!='error'})
            for key in ('within5','by6'):
                row[key+'_pct'],row[key+'_se'] = ratio(s[key],s['n'])
                row[key+'_delta_pp'],row[key+'_delta_se'] = ratio(s[key]-baseline[key],s['n'])
            for key,num in (('mae',s['error']),('delta',s['error']-baseline['error'])):
                for suffix,v in zip(('_m','_se_m'),ratio(num,s['eligible']),strict=True):
                    row[key+suffix] = round(v/100.,5) if v!='' else ''
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    save(args.out,summary(*collect(args.folder)))
