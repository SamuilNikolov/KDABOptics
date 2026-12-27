"""Compare camera-supported correction actions on the first qualifying prefix."""
import argparse
from pathlib import Path

import numpy as np

from .age_results import ratio
from .distance_model import decisions,FIELDS,load,MODEL
from .distance_trials import CASES,EDGES,FIRST,N,SIGNS,clips,read,design
from .receiver_results import save
from .scan_transfer_results import frozen
from .split_scan_model import LEVELS,scores,first_pass
from .split_scan_results import evaluate
from .split_scan_trials import META


def score(a,lengths,truth,spec):
    x = a[:,len(META):]
    raw = x[:,FIELDS.index('distance')]
    ref = first_pass(a[:,META.index('reference')],lengths,.5)
    bank = {'reference':evaluate(a,lengths,truth,ref,True)}
    legacy = frozen()
    old = scores(x,legacy['weights'])
    for name in ('both','blend'):
        cut = legacy['cut'][name][LEVELS.index(.02)]
        idx = first_pass(old[name],lengths,cut)
        bank[name] = evaluate(a,lengths,truth,idx)
    # Retain identical stopping times for the unadjusted counterfactual.
    altered = a.astype(float)
    for name,(s,d) in decisions(x,spec['models']).items():
        idx = first_pass(s,lengths,spec['cuts'][name])
        if name=='optical':
            bank['unchanged'] = evaluate(a,lengths,truth,idx)
        altered[:,len(META)+FIELDS.index('distance')] = d
        bank[name] = evaluate(altered,lengths,truth,idx)
        changed = np.append(abs(raw-d)>1e-5,False)[idx].reshape(-1,3)[:,1:]
        bank[name]['adjusted'] = changed.sum(axis=1)
    for data in bank.values():
        data.setdefault('adjusted',np.zeros_like(data['n']))
    return bank


def collect(folder,spec):
    rows,labels = [],[]
    batch = 12*len(clips('test'))*len(CASES)*3
    result = {}
    for r in read(folder):
        for s in SIGNS:
            rows.append(r['arms'][s])
            labels.append(s*r['size'])
        if len(rows)==batch:
            lengths = np.array([len(a) for a in rows])
            records = score(np.concatenate(rows),lengths,np.repeat(labels,lengths),spec)
            for name,stats in records.items():
                for k,v in stats.items():
                    result.setdefault(name,{}).setdefault(k,[]).append(v)
            rows,labels = [],[]
    if rows or len(result['optical']['n'])!=N//12:
        raise ValueError('incomplete timing blocks')
    return {name:{k:np.concatenate(v) for k,v in data.items()} for name,data in result.items()}


def groups():
    cases = np.tile(CASES,N*len(clips('test')))
    sizes,offsets = np.repeat([design(seed,name) for seed in range(FIRST,FIRST+N)
                               for name in clips('test')],len(CASES),axis=0).T
    for c in ('all',*CASES):
        use = cases==c if c!='all' else np.ones(len(cases),bool)
        yield c,'all','all',use
        for l,r in zip(EDGES[:-1],EDGES[1:],strict=True):
            yield c,f'{l:g}-{r:g}','all',use & (sizes>=l) & (sizes<r)
        for k,group in (('before',offsets<0.),('same',offsets==0.),('after',offsets>0.)):
            yield c,'all',k,use & group


def summary(bank):
    blocks = N//12
    for case,size,offset,mask in groups():
        values = {m:{k:v[mask].reshape(blocks,-1).sum(axis=1) for k,v in r.items()}
                  for m,r in bank.items()}
        for name,s in values.items():
            out = dict(case=case,size_band_m=size,offset=offset,method=name,blocks=blocks)
            out.update({k:int(v.sum()) for k,v in s.items() if k!='error'})
            out['mae_m'] = round(float(s['error'].sum())/out['eligible'],4) if out['eligible'] else ''
            delta,se = ratio(s['error']-values['unchanged']['error'],s['eligible'])
            # A paired error contrast only makes sense on identical responses.
            out['action_delta_mae_m'] = round(delta/100.,5) if name=='optical' and delta!='' else ''
            out['action_delta_mae_se_m'] = round(se/100.,5) if name=='optical' and se!='' else ''
            for field in ('false','within5','by6','paired'):
                den = s['controls' if field=='false' else 'n']
                out[field+'_pct'],out[field+'_se'] = ratio(s[field],den)
                for ref in ('blend','both','motion','unchanged','zero'):
                    out[field+'_'+ref+'_pp'],out[field+'_'+ref+'_se'] = ratio(
                        s[field]-values[ref][field],den)
            yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=MODEL)
    args = p.parse_args()
    save(args.out,summary(collect(args.folder,load(args.model))))
