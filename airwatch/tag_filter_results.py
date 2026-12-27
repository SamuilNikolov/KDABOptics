"""Paired displacement and optical availability with causal timestamp filters."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import tag_filter_trials as trial
from . import tag_adapt as adapt
from . import aid_floor as aid
from .age_results import ratio
from .aid_results import score
from .endpoint_fit import constrain
from .history_floor import credit,lower,maxima
from .receiver_results import save

METHODS = ('uniform','guard','adaptive')


def cases(folder,split,model):
    panel = trial.data(folder,split)
    for j,(sigma,rule) in enumerate(trial.CASES):
        which = np.arange(len(panel[-1])//3)%len(trial.CASES)==j
        meta,rows,x,ns = aid.take(panel,which)
        q = adapt.prepare(rows,x,ns)
        labels = aid.targets(meta)
        for key,part in adapt.components(q,model['weights']):
            if key in METHODS:
                yield sigma,rule,key,part,labels,ns,q['v']['point']


def calibration(folder,model):
    peak = {}
    for sigma,rule,key,(d,b,s,valid),labels,ns,_ in cases(folder,'dev',model):
        z = (abs(d)-b-credit(d,labels))/s
        peak[sigma,rule,key] = maxima(np.where(valid,z,-np.inf),ns,1)
    cuts = {}
    for sigma,rule,key in peak:
        cuts[sigma,rule,key,'matched'] = aid.thresholds(peak[sigma,rule,key])[0]
        combined = np.maximum.reduce([v for (_,r,k),v in peak.items() if r==rule and k==key])
        cuts[sigma,rule,key,'joint'] = aid.thresholds(combined)[0]
    return cuts


def summarize(records):
    def group(v):
        return v.reshape(10,-1).sum(1)
    for (sigma,rule,key,cal),(cut,stats) in records.items():
        ref = records[sigma,'direct',key,cal][1]
        row = dict(jitter_ms=sigma,filter=rule,method=key,calibration=cal,cut=cut)
        for name in ('triplets','eligible','claimed','supported','by6','within5','control',
                     'any_excess','excessive','seen','opportunities'):
            row[name] = int(stats[name].sum())
            if name in ('supported','by6','within5','control','any_excess','seen'):
                n = 'triplets' if name in ('control','any_excess','seen') else 'eligible'
                denom = group(stats[n])*(3 if name=='seen' else 1)
                gain = group(stats[name].astype(float)-ref[name])
                row[name+'_pp'],row[name+'_se'] = ratio(gain,denom)
        count = row['supported']
        row['mae_m'] = round(float(stats['sum_error'].sum())/count,4) if count else ''
        yield row


def results(folder):
    spec = adapt.validate(json.loads(adapt.MODEL.read_text()))
    cuts = calibration(folder,spec)
    baseline = aid.validate(json.loads(aid.MODEL.read_text()))['cuts']['both']['verified'][0]
    role,start,n = trial.SETS['test']
    size = np.array([trial.design('test',i,name)[0] for i in range(start,start+n)
                     for name in trial.clips(role)])
    records = {}
    for sigma,rule,key,part,labels,ns,estimate in cases(folder,'test',spec):
        profiles = ('fixed','common','joint','matched') if key=='uniform' else ('common','joint','matched')
        for cal in profiles:
            if cal=='fixed':
                cut = baseline
            elif cal=='common':
                cut = spec['cuts']['common'][key]
            else:
                cut = cuts[sigma,rule,key,cal]
            d = lower(part,cut)
            p = constrain({'p':estimate},d)['p']
            scored = score(d,(p,*part[1:]),ns,labels,size,10.)
            records[sigma,rule,key,cal] = cut,scored
    yield from summarize(records)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
