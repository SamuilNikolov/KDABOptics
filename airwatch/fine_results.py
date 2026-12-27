"""Paired small-displacement benchmark with frozen calibration."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .fine_model import MODES,MODEL,freeze,gather,scores,validate
from .fine_trials import CASES,SETS,SIZES,OFFSETS,design
from .receiver_results import save
from .revision_trials import clips
from .scan_transfer_results import frozen
from .split_scan_model import LEVELS,first_pass,scores as legacy
from .split_scan_results import evaluate
from .split_scan_trials import META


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


def measure(a,lengths,truth,spec):
    def record(values,cut,reference=False):
        idx = first_pass(values,lengths,cut)
        return evaluate(a,lengths,truth,idx,reference)
    x = a[:,len(META):]
    prev = frozen()
    old = legacy(x,prev['weights'])['blend']
    cut = prev['cut']['blend'][LEVELS.index(.02)]
    records = {'reference':record(a[:,META.index('reference')],.5,True),
               'frozen_blend':record(old,cut)}
    cuts = {'reference':'','frozen_blend':cut}
    for method,values in scores(x,spec['weights']).items():
        for mode in MODES:
            key = mode+'_'+method
            cuts[key] = spec['cut'][method][mode]
            records[key] = record(values,cuts[key])
    return records,cuts


def summary(records,cuts,layout,blocks):
    for case,size,offset,mask in layout:
        values = {k:{name:v[mask].reshape(blocks,-1).sum(axis=1) for name,v in data.items()}
                  for k,data in records.items()}
        for method,total in values.items():
            out = dict(case=case,size_m=size,offset_s=offset,method=method,
                       cut=cuts[method],blocks=blocks)
            out.update({k:int(v.sum()) for k,v in total.items() if k!='error'})
            out['mae_m'] = (round(float(total['error'].sum())/out['eligible'],4)
                            if out['eligible'] else '')
            mode = 'union' if method.startswith('union_') else 'tag'
            for name in ('false','within5','by6'):
                denom = total['controls' if name=='false' else 'n']
                out[name+'_pct'],out[name+'_se'] = ratio(total[name],denom)
                for label,alt in (('ref','reference'),('motion',mode+'_motion'),('z',mode+'_z')):
                    out[name+'_'+label+'_pp'],out[name+'_'+label+'_se'] = ratio(
                        total[name]-values[alt][name],denom)
            yield out


def results(folder,spec):
    validate(spec)
    records,cuts = measure(*gather(folder,'test'),spec)
    yield from summary(records,cuts,slices(),SETS['test'][2]//12)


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
