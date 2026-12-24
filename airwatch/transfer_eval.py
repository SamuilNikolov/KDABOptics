"""Evaluate the first causal decisions, preserving the same clean history per intervention."""
import argparse
from collections import defaultdict
import csv
from itertools import groupby
from pathlib import Path

import numpy as np

from .latency_bank import RULES
from .latency_study import batches
from .transfer_model import decisions,load
from .transfer_data import held,extra,TEST

BASELINES = ('bias','joint','guard_image')
FIELDS = ('control','raw','wrong_link','signed','within5','adjusted5','ahead5','behind5',
          'covered','width','delay','error','adjusted_error')


def first(indices,hit,n):
    out = np.full(n,-1,dtype=int)
    active = np.flatnonzero(hit)
    if len(active):
        _,pos = np.unique(indices[active],return_index=True)
        out[indices[active[pos]]] = active[pos]
    return out


def evaluate(group,events,take,optical,interval):
    """Score labels are read only after selecting first decisions."""
    times,early,identity,estimate = events
    seed,profiles,truth,control = group
    raw = take>=0
    safe = np.maximum(0,take)
    false = raw[control]
    bad = raw & optical & ~identity[safe]
    amount = estimate[safe]
    signed = raw & ~false & ~bad & ~early[safe] & (truth*amount>0)
    err = np.abs(amount-truth)
    within = signed & (err<=5.)
    delay = np.where(signed,times[safe],np.nan)
    width = np.full(len(take),np.nan)
    covered = np.zeros(len(take),bool)
    adjusted = amount
    if interval is not None:
        lo,adjusted,hi = interval[safe].T
        covered = signed & (lo<=truth) & (truth<=hi)
        width = np.where(signed,hi-lo,np.nan)
    residual = np.abs(adjusted-truth)
    corrected = signed & (residual<=5.) & (adjusted*truth>0)
    return np.column_stack((false,raw,bad,signed,within,corrected,corrected & (truth>0),
                            corrected & (truth<0),covered,width,delay,np.where(signed,err,np.nan),
                            np.where(signed,residual,np.nan)))


def score_block(records,models):
    # Gather all candidates per arm in causal order. Keep even empty histories.
    meta,idx,rows = [],[],[]
    for rec in records:
        if not held(rec['clip']):
            raise ValueError('expected unseen aircraft')
        control = len(meta)
        for s,seq in sorted(rec['rows'].items(),key=lambda p:abs(float(p[0]))):
            if len(meta)==control and float(s)!=0:
                raise ValueError('missing control')
            idx.extend([len(meta)]*len(seq))
            rows.extend(seq)
            meta.append((rec['seed'],rec['profile'],float(s),control))
    seed,profiles,truth,control = group = tuple(np.asarray(a) for a in zip(*meta))
    time,early,link,flags,x = zip(*rows)
    values = np.asarray(x,dtype='f')
    flags,idx = np.asarray(flags),np.asarray(idx)
    events = (np.asarray(time),np.asarray(early,bool),np.asarray(link)=='verified',
              np.asarray(x,dtype=float)[:,1])
    for name in BASELINES:
        active = flags&(1<<RULES.index(name))
        take = first(idx,active,len(meta))
        yield group,name,evaluate(group,events,take,name!='bias',None)
    for name,model in models.items():
        direct,supported,interval = decisions(values,model)
        if name=='motion':
            take = first(idx,direct,len(meta))
            yield group,'motion',evaluate(group,events,take,False,interval)
        take = first(idx,supported,len(meta))
        yield group,name+'_image',evaluate(group,events,take,True,interval)


def median(x):
    finite = x[np.isfinite(x)]
    return round(float(np.median(finite)),5) if len(finite) else ''


def paired(x,y,seed):
    """Pair signs, control and all clips within each independent seed."""
    diff = x-y
    ids,group = np.unique(seed,return_inverse=True)
    n = np.bincount(group)
    if len(ids)<2 or n.min()!=n.max():
        raise ValueError('expected balanced independent timing batches')
    deltas = 100.*np.bincount(group,weights=diff)/n
    return round(float(deltas.mean()),5),round(float(deltas.std(ddof=1)/np.sqrt(len(ids))),5)


def summarize(records,models):
    hist = defaultdict(list)
    grouping = []
    for _,block in groupby(records,key=lambda r:r['seed']):
        for group,name,results in score_block(block,models):
            if name==BASELINES[0]:
                grouping.append(group[:3])
            hist[name].append(results)
    seed,profiles,truth = [np.concatenate(v) for v in zip(*grouping)]
    tables = {name:np.concatenate(v) for name,v in hist.items()}
    for p in sorted(set(profiles)):
        for size in sorted(set(abs(truth))-{0.}):
            mask = (profiles==p) & (np.abs(truth)==size)
            for name,t in tables.items():
                row = dict(zip(FIELDS,t[mask].T,strict=True))
                n = len(row['raw'])
                if not n or n%2 or row['control'].sum()%2:
                    raise ValueError('unpaired histories')
                r = dict(profile=p,size=int(size),method=name,controls=n//2,
                         false=int(row['control'].sum()/2),n=n)
                for k in ('raw','wrong_link','signed','within5','adjusted5','ahead5','behind5'):
                    r[k] = int(row[k].sum())
                r['covered'] = int(row['covered'].sum()) if np.isfinite(row['width']).any() else ''
                for k in ('width','delay','error','adjusted_error'):
                    r[k+'_p50'] = median(row[k])
                comparator = 'motion_image' if 'motion_image' in tables else 'continuous_image'
                for label,ref in [('correction',row['within5']),
                                  ('vs_guard',tables['guard_image'][mask,FIELDS.index('adjusted5')]),
                                  ('vs_'+comparator,tables[comparator][mask,FIELDS.index('adjusted5')])]:
                    r[label+'_pp'],r[label+'_se'] = paired(row['adjusted5'],ref,seed[mask])
                yield r


def run(bank,other,model,dest):
    models = load(model)
    dest.mkdir(exist_ok=False)
    for key,records in [('held',(r for r in batches(bank,*TEST) if held(r['clip']))),
                        ('challenge',extra(other,'challenge'))]:
        results = list(summarize(records,models))
        with (dest/(key+'.csv')).open('x',encoding='utf8',newline='') as f:
            out = csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
            out.writeheader()
            out.writerows(results)
        print(key,len(results),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('bank','other','model','dest'):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    run(args.bank,args.other,args.model,args.dest)
