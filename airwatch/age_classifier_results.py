"""Paired classification, metre accuracy and unshifted control counts."""
import argparse
from datetime import datetime
from itertools import groupby
import json
from pathlib import Path
import time

import numpy as np

from flight import Fleet
from .age_classifier import METHODS,LIMITS,batch
from .age_evidence_cache import load
from .age_replication import SETS,read
from .age_results import ratio
from .age_transfer_trials import CONDITIONS,SIGNS,draws
from .freshness_trials import draw
from .receiver_results import save
from .revision_trials import clips

ARMS = ('age','spatial','control')


def step_size(start,arms):
    # Evaluation label only. Both arms have identical additive noise.
    quiet,step = arms['control'],arms['spatial']
    i = int(np.searchsorted(quiet['pulse'],start))
    if not 0<i<len(quiet['pulse']):
        raise ValueError('unbracketed switch')
    along = np.sum((step['point']-quiet['point'])*quiet['axis'],axis=1)
    return float(along[i]-along[i-1])


def labels(folder,cache,split,stop):
    fleet = Fleet()
    for (seed,name),group in groupby(read(folder,split),lambda r:(r['seed'],r['name'])):
        if stop():
            raise TimeoutError('stopped between clips')
        scene = draw(name,seed,cache,fleet)
        for r,simulation in zip(group,draws(scene,name,seed),strict=True):
            case,direction,start,arms,_,_ = simulation
            if (case,direction)!=(r['case'],r['direction']):
                raise ValueError('inconsistent replay order')
            truth = step_size(start,arms)
            event = r['events']['spatial']
            for h,j in ((0.,0),(3.5,2)):
                key = seed,name,case,direction,h
                value = event['updates'][j]['estimate_m'] if event else None
                yield key,truth,value


def classify_rows(rows,spec):
    # Predict each arm separately before reading displacement truth.
    scores = np.full((len(rows),len(ARMS),len(METHODS)),-np.inf)
    for i,key in enumerate(ARMS):
        found = [j for j,r in enumerate(rows) if r['observed'][key] is not None]
        scores[found,i] = batch([rows[j]['observed'][key] for j in found],spec)
    return scores


def metrics(rows,values,prediction):
    observed = np.array([[r['observed'][k] is not None for k in ARMS] for r in rows])
    sign = [1 if r['direction']=='recovery' else -1 for r in rows]
    correct = np.array([[r['eligible'][k] and r['observed'][k]['sign']==s
                         for k in ARMS[:2]] for r,s in zip(rows,sign,strict=True)])
    pairs = correct.all(axis=1)
    valid = correct[:,1] & ~observed[:,2]
    near = valid & np.array([v is not None and v*t>0. and abs(v-t)<=5. for t,v in values])
    a,b,c = prediction.T
    return dict(n=np.ones(len(rows),int),pairs=pairs,tp=pairs & b,fp=pairs & a,
                age_response=observed[:,0],control_response=observed[:,2],valid=valid,
                within5_raw=near,age_called=a,spatial_called=valid & b,
                control_called=c,within5=near & b,unverified_early_or_wrong=b & ~correct[:,1])


def summarize(rows,truth,scores,spec,split):
    role,first,count = SETS[split]
    values = []
    for r,(key,amount,estimate) in zip(rows,truth,strict=True):
        if key!=tuple(r[k] for k in ('seed','name','case','direction','horizon')):
            raise ValueError('different score and label histories')
        values.append((amount,estimate))
    for case in (*CONDITIONS,'pooled'):
        n = len(clips(role))*(len(CONDITIONS) if case=='pooled' else 1)
        for direction in SIGNS:
            for h in (0.,3.5):
                idx = sorted((i for i,r in enumerate(rows)
                              if (r['case']==case or case=='pooled') and
                              (r['direction'],r['horizon'])==(direction,h)),
                             key=lambda i:rows[i]['seed'])
                if [rows[i]['seed'] for i in idx]!=list(np.repeat(np.arange(first,first+count),n)):
                    raise ValueError('incomplete clusters')
                selected = [rows[i] for i in idx]
                labels = [values[i] for i in idx]
                for rule in LIMITS:
                    out = {}
                    for j,method in enumerate(METHODS):
                        flags = scores[idx,:,j]>spec['thresholds'][rule][method]
                        stats = metrics(selected,labels,flags)
                        out[method] = {k:v.reshape(count,n).sum(axis=1) for k,v in stats.items()}
                    baseline = out['by_sign']
                    for method,v in out.items():
                        result = dict(case=case,direction=direction,horizon_s=h,model=method,rule=rule,seeds=count)
                        result.update({k:int(x.sum()) for k,x in v.items()})
                        # The reference has the same calibration policy.
                        for key,x,y in (
                            ('balanced',(v['pairs']+v['tp']-v['fp'])/2.,v['pairs']),
                            ('vs_sign',(v['tp']-v['fp']-baseline['tp']+baseline['fp'])/2.,v['pairs']),
                            ('age',v['age_called'],v['n']),
                            ('accurate',v['within5'],v['n']),
                            ('net',v['within5']-v['age_called'],v['n'])):
                            result[key+'_pct'],result[key+'_se_pp'] = ratio(x,y)
                        for ref in ('by_sign','motion'):
                            for metric in ('within5','age_called'):
                                key = metric+'_vs_'+ref
                                delta = v[metric]-out[ref][metric]
                                result[key+'_pp'],result[key+'_se_pp'] = ratio(delta,v['n'])
                        yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=('tune','replicate'),default='replicate')
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    def stop():
        return (time.time()>=a.until.timestamp() or (a.folder/'STOP').exists()
                or (a.folder/'Replication'/'STOP').exists())
    spec = json.loads(a.model.read_text(encoding='utf8'))
    rows = load(a.folder/f'evidence_{a.split}.gz',a.split)
    scores = classify_rows(rows,spec)
    source = labels(a.folder/'Replication',a.cache,a.split,stop)
    save(a.out,summarize(rows,source,scores,spec,a.split))
