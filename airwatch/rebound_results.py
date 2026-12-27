"""Compare persistent displacement indications under brief and lasting timing faults."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .rebound_model import MODES,MODEL,data,freeze,scores,validate
from .rebound_trials import CASES,META,SETS,SIZES,OFFSETS,design
from .receiver_results import save
from .revision_trials import clips
from .split_scan_model import first_pass


def evaluate(meta,ns,truth,idx,distance):
    if (len(idx)!=len(ns) or len(idx)%3 or np.any(idx<0) or np.any(idx>len(meta))
            or len(distance)!=len(meta) or len(truth)!=len(meta)):
        raise ValueError('bad decisions')
    found = idx.reshape(-1,3)<len(meta)
    ctrl = found[:,0]
    active = found[:,1:]
    def shifted(v):
        return np.append(v,0.)[idx].reshape(-1,3)[:,1:]
    early = active & (shifted(meta[:,META.index('early')])>0.)
    verified = shifted(meta[:,META.index('verified')])>0.
    useful = active & ~early & verified
    d,target = shifted(distance),shifted(truth)
    signed = useful & (d*target>0.)
    paired = signed & ~ctrl[:,None]
    error = abs(d-target)
    hit = paired & (error<=5.)
    lag = shifted(meta[:,META.index('decision')])
    def n(x):
        return x.sum(axis=1)
    return dict(controls=np.ones(len(ctrl)),false=ctrl,n=np.full(len(ctrl),2),response=n(active),
                early=n(early),unverified=n(active & ~early & ~verified),eligible=n(useful),
                wrong=n(useful & ~signed),paired=n(paired),within5=n(hit),
                ahead=hit[:,0],behind=hit[:,1],by6=n(hit & (lag<=6.)),
                error=np.where(useful,error,0.).sum(axis=1))


def measure(meta,x,ns,truth,spec):
    idx = first_pass(meta[:,META.index('reference')],ns,.5)
    records = dict(reference=evaluate(meta,ns,truth,idx,meta[:,META.index('ref_distance')]))
    cuts = {'reference':''}
    for method,(score,d) in scores(x,spec['weights']).items():
        for mode in MODES:
            key = mode+'_'+method
            cuts[key] = spec['cuts'][method][mode]
            idx = first_pass(score,ns,cuts[key])
            records[key] = evaluate(meta,ns,truth,idx,d)
    return records,cuts


def slices():
    role,start,n = SETS['test']
    names = np.tile(CASES,n*len(clips(role)))
    size,offset = np.repeat([design('test',i) for i in range(start,start+n)],
                            len(clips(role))*len(CASES),axis=0).T
    for case in CASES:
        yield case,'all','all',names==case
        for m in SIZES:
            yield case,m,'all',(names==case)&(size==m)
        for dt in OFFSETS:
            yield case,'all',dt,(names==case)&(offset==dt)


def summary(records,cuts):
    blocks = SETS['test'][2]//12
    for case,size,offset,mask in slices():
        values = {k:{name:v[mask].reshape(blocks,-1).sum(axis=1) for name,v in data.items()}
                  for k,data in records.items()}
        for method,total in values.items():
            out = dict(case=case,size_m=size,offset_s=offset,method=method,
                       cut=cuts[method],blocks=blocks)
            out.update({k:int(v.sum()) for k,v in total.items() if k!='error'})
            out['mae_m'] = (round(float(total['error'].sum())/out['eligible'],4)
                            if out['eligible'] else '')
            mode = 'wide' if method.startswith('wide_') else 'short'
            for name in ('false','within5','by6'):
                denom = total['controls' if name=='false' else 'n']
                out[name+'_pct'],out[name+'_se'] = ratio(total[name],denom)
                for label in ('reference','plain','mixed','motion'):
                    alt = label if label=='reference' else mode+'_'+label
                    out[name+'_'+label+'_pp'],out[name+'_'+label+'_se'] = ratio(
                        total[name]-values[alt][name],denom)
            yield out


def results(folder,spec):
    validate(spec)
    yield from summary(*measure(*data(folder,'test'),spec))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--freeze',type=Path)
    g.add_argument('--model',type=Path,default=MODEL)
    a = p.parse_args()
    spec = freeze(a.folder,a.freeze) if a.freeze else json.loads(a.model.read_text())
    save(a.out,results(a.folder,spec))
