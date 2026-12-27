"""Paired utility of background receipt gaps as a conservative screen."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .phase import load
from .phase_results import read,inputs
from .receipt_switch_results import assess
from .receiver_results import save
from .split_scan_model import owners
from .station_trials import SETS,COUNTS,CONTEXTS,restore,plan


def samples(folder,station,split):
    if json.loads((station/'design.json').read_text())!=plan():
        raise ValueError('changed station replay')
    x,lengths,case,seed,truth = read(folder,split)
    _,start,n = SETS[split]
    chunks = [restore(station/f'{i}.gz',i,b)
              for i,b in zip(range(start,start+n),np.split(lengths,n),strict=True)]
    index = owners(lengths)
    for label,(target,_) in CONTEXTS.items():
        mask = case==target
        records = x[mask[index]]
        stats = np.concatenate([b[label] for b in chunks])
        if len(stats)!=len(records):
            raise ValueError('incompatible event count')
        yield label,records,lengths[mask],seed[mask],truth[mask[::3]],stats


def calibrate(folder,station):
    bank = []
    for label,_,lengths,seed,_,scores in samples(folder,station,'dev'):
        if label in ('normal','renewal','wander','loss'):
            peak = np.full((len(lengths),len(COUNTS)),-np.inf)
            np.maximum.at(peak,owners(lengths),scores)
            bank.append(peak[seed>=SETS['dev'][1]+24])
    full = np.concatenate(bank)
    rank = int(np.ceil(.98*(len(full)+1)))
    cuts = np.sort(full,axis=0)[rank-1]
    if not np.isfinite(cuts).all():
        raise ValueError('empty station calibration')
    return dict(counts=list(COUNTS),cuts=cuts.tolist(),histories=len(full))


def report(folder,station,config,spec):
    cuts = np.asarray(config['cuts'])
    if config['counts']!=list(COUNTS) or cuts.shape!=(len(COUNTS),) or not np.isfinite(cuts).all():
        raise ValueError('invalid station model')
    blocks = SETS['test'][2]//12
    for label,x,lengths,_,truth,stats in samples(folder,station,'test'):
        ref,both,blend = x[:,3:6].T
        reset = inputs(x,spec['model'])['reset']>spec['cuts']['reset']
        for i,count in enumerate(COUNTS):
            silent = stats[:,i]>cuts[i]
            bank = dict(reference=ref,both=both,reset=np.where(reset,both,ref),
                        station=np.where(silent,both,ref),either=np.where(silent|reset,both,ref),
                        blend=np.where(silent,blend,ref),confirm=np.where(silent&reset,both,ref))
            totals = {}
            for method,values in bank.items():
                scores = assess(x,lengths,values,truth)
                totals[method] = {k:v.reshape(blocks,-1).sum(axis=1) for k,v in scores.items()}
            for method,s in totals.items():
                row = dict(case=label,streams=count,method=method,blocks=blocks)
                row.update({k:int(v.sum()) for k,v in s.items()})
                for field in ('false','within5','by6'):
                    den = s['controls' if field=='false' else 'n']
                    row[field+'_pct'],row[field+'_se'] = ratio(s[field],den)
                    for base in ('reference','reset','station'):
                        row[field+'_'+base+'_pp'],row[field+'_'+base+'_se'] = ratio(
                            s[field]-totals[base][field],den)
                yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('station',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('--evaluate',type=Path)
    a = p.parse_args()
    if a.evaluate:
        config = json.loads(a.model.read_text())
        save(a.evaluate,report(a.folder,a.station,config,load()))
    else:
        config = calibrate(a.folder,a.station)
        with a.model.open('x',encoding='utf8',newline='\n') as f:
            json.dump(config,f,indent=2,allow_nan=False)
            f.write('\n')
