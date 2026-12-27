"""Compare fixed and matched cutoffs across simulated timestamp qualities."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import aid_floor as aid
from . import tag_precision_trials as study
from .age_results import ratio
from .aid_results import score
from .endpoint_fit import constrain,estimates
from .history_floor import credit,maxima,lower
from .receiver_results import save
from .split_scan_model import first_pass

METHODS = ('verified','learn_step')


def batches(folder,split,spec):
    dataset = study.data(folder,split)
    for j,case in enumerate(study.CASES):
        mask = np.arange(len(dataset[-1])//3)%len(study.CASES)==j
        meta,rows,x,ns = aid.take(dataset,mask)
        q = aid.extract(rows,x,ns,True)
        parts = dict(aid.components(q,spec['weights']['both']))
        yield case,aid.targets(meta),rows,ns,parts


def calibration(folder,spec):
    result = {}
    for case,labels,_,ns,parts in batches(folder,'dev',spec):
        result[case] = {}
        for key in METHODS:
            d,b,s,active = parts[key]
            excess = (abs(d)-b-credit(d,labels))/s
            peak = maxima(np.where(active,excess,-np.inf),ns,1)
            result[case][key] = aid.thresholds(peak)[0]
    return result


def evaluate(part,cut,labels,rows,ns,size):
    d = lower(part,cut)
    selected = np.zeros(len(rows),bool)
    first = first_pass(abs(d),ns,10.)
    selected[first[first<len(rows)]] = True
    full = constrain(estimates(rows,ns,selected),d)['both']
    result = score(d,part,ns,labels,size,10.)
    updated = score(d,(full,*part[1:]),ns,labels,size,10.)
    result['new_within5'] = updated['within5']
    result['new_error'] = updated['sum_error']
    return result


def summarize(records,cuts):
    def block(v):
        return v.reshape(10,-1).sum(1)
    for (case,method,mode),stats in records.items():
        row = dict(case=case,method=method,calibration=mode,cut=cuts[case,method,mode])
        for k,v in stats.items():
            if k in ('sum_error','new_error'):
                total = stats['supported'].sum()
                row[k+'_mae_m'] = round(float(v.sum()/total),4) if total else ''
            else:
                row[k] = int(v.sum())
        for name in ('supported','within5','new_within5','control','any_excess'):
            denom = block(stats['triplets' if name in ('control','any_excess') else 'eligible'])
            x = block(stats[name])
            row[name+'_pct'],row[name+'_se'] = ratio(x,denom)
            for label,ref in (('ms50',('ms50',method,mode)),('fixed',(case,method,'fixed'))):
                diff = x-block(records[ref][name])
                row[name+'_'+label+'_pp'],row[name+'_'+label+'_se'] = ratio(diff,denom)
        row['endpoint_gain_pp'],row['endpoint_gain_se'] = ratio(
            block(stats['new_within5']-stats['within5']),block(stats['eligible']))
        yield row


def results(folder):
    spec = aid.validate(json.loads(aid.MODEL.read_text()))
    trained = calibration(folder,spec)
    role,first,n = study.SETS['test']
    size = np.array([study.design('test',i,name)[0] for i in range(first,first+n)
                     for name in study.clips(role)])
    records,cuts = {},{}
    for case,labels,rows,ns,parts in batches(folder,'test',spec):
        for key in METHODS:
            for mode,cut in (('fixed',spec['cuts']['both'][key][0]),
                             ('stress',spec['cuts']['stress'][key][0]),
                             ('matched',trained[case][key])):
                index = case,key,mode
                cuts[index] = cut
                records[index] = evaluate(parts[key],cut,labels,rows,ns,size)
    yield from summarize(records,cuts)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
