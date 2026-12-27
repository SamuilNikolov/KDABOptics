"""Paired measurement value for a 1 Hz optical discrepancy diagnostic."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .aid_floor import (LEVELS,MODEL,components,equipment,freeze,limits,
                        study,tables,validate)
from .history_results import THRESHOLDS,outcomes
from .receiver_results import save
from .split_scan_model import first_pass,owners


def score(d,part,ns,truth,size,threshold):
    stats = outcomes(d,ns,truth,size,threshold)
    estimate,_,_,active = part
    idx = owners(ns)
    count = np.bincount(idx[active],minlength=len(ns)).reshape(-1,3)
    stats['opportunities'] = count.sum(1)
    stats['seen'] = (count>0).sum(1)
    first = first_pass(abs(d),ns,threshold)
    x = np.append(estimate,0.)[first].reshape(-1,3)[:,1:]
    actual = np.append(truth['current'],0.)[first].reshape(-1,3)[:,1:]
    ok = np.column_stack([stats['start_ahead'],stats['start_behind']])
    err = abs(x-actual)
    stats['within5'] = (ok&(err<=5.)).sum(1)
    stats['within10'] = (ok&(err<=10.)).sum(1)
    stats['sum_error'] = (ok*err).sum(1)
    return stats


def summarize(records,blocks,size):
    def aggregate(x,mask):
        return (x*mask).reshape(blocks,-1).sum(1)
    all_rows = np.ones(len(size),bool)
    for (alpha,threshold,mode,case,key),stats in records.items():
        def ref(label,method=key):
            return records[alpha,threshold,'nominal',label,method]
        compare = dict(raw=ref('raw'),camera=ref('camera'),clock=ref('clock'),
                       both=ref('both'),verified=ref(case,'verified'))
        masks = dict(all=all_rows)
        if alpha==.02 and threshold==10.:
            masks.update(small=size<25.,medium=(size>=25.)&(size<45.),large=size>=45.)
        for band,mask in masks.items():
            row = dict(target=alpha,threshold_m=threshold,calibration=mode,
                       case=case,method=key,band=band,blocks=blocks)
            row.update({k:int(v[mask].sum()) for k,v in stats.items() if k!='sum_error'})
            n = row['supported']
            row['mae_m'] = round(float(stats['sum_error'][mask].sum())/n,4) if n else ''
            for k in ('supported','by6','within5','control','any_excess'):
                denom = aggregate(stats['triplets' if k in ('control','any_excess')
                                        else 'eligible'],mask)
                value = aggregate(stats[k],mask)
                row[k+'_pct'],row[k+'_se'] = ratio(value,denom)
                for label,other in compare.items():
                    diff = value-aggregate(other[k],mask)
                    row[k+'_'+label+'_pp'],row[k+'_'+label+'_se'] = ratio(diff,denom)
            yield row


def results(folder,spec):
    validate(spec)
    test = study.data(folder,'test')
    role,first,n = study.SETS['test']
    size = np.array([study.design('test',i,name)[0] for i in range(first,first+n)
                     for name in study.clips(role)])
    records = {}
    for case in study.CASES:
        inp,truth,ns = tables(test,case)
        mode = equipment(case)
        parts = dict(components(inp,spec['weights'][mode]))
        for j,alpha in enumerate(LEVELS):
            for stress in ([False,True] if mode=='both' else [False]):
                for key,d in limits(inp,spec,mode,j,stress).items():
                    for threshold in THRESHOLDS:
                        idx = alpha,threshold,'stress' if stress else 'nominal',case,key
                        records[idx] = score(d,parts[key],ns,truth,size,threshold)
    yield from summarize(records,n//12,size)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    spec = freeze(a.folder,a.freeze) if a.freeze else json.loads(MODEL.read_text())
    save(a.out,results(a.folder,spec))
