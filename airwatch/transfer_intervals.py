"""Stress delay-direction balance, signed augmentation and conditional uncertainty."""
import argparse
import csv
import json
from math import ceil
from pathlib import Path

import numpy as np

from .latency_bank import FEATURES
from .transfer_data import extra,CAL,STRESS,held
from .transfer_eval import first,median,paired
from .transfer_model import Examples,examples,train,decisions,load
from .transfer_train import known,collect_controls,calibrate


def mirror(data):
    """Reverse signed displacement features. The optical support feature is sign-aligned."""
    reflected = data.observations.copy()
    reflected[:,[0,1,4,14]] *= -1
    def both(a):
        return np.concatenate((a,a))
    return Examples(np.concatenate((data.observations,reflected)),both(data.correct),
                    np.concatenate((data.correction_s,-data.correction_s)),both(data.weight))


def balanced(bank,other):
    x = examples(r for r in extra(other,'continuous') if r['profile'] in ('hidden','recovery','ordinary'))
    controls = collect_controls(known(bank,CAL))
    models = {'balanced':train(x,True),'reflected':train(mirror(x),True)}
    for model in models.values():
        calibrate(controls,model)
    return models


def pool(records,expect_held):
    # Each group contains one clean and four shifted histories, in paired order.
    meta,idx,rows = [],[],[]
    for r in records:
        if held(r['clip'])!=expect_held:
            raise ValueError('crossed train/test split')
        arms = sorted(r['rows'].items(),key=lambda p:abs(float(p[0])))
        if len(arms)!=5 or float(arms[0][0])!=0:
            raise ValueError('expected four interventions and one clean history')
        for s,seq in arms:
            idx.extend([len(meta)]*len(seq))
            rows.extend(seq)
            meta.append((r['seed'],r['profile'],float(s),r['clip'].rsplit('_',1)[-1]))
    truth = [np.asarray(x) for x in zip(*meta)]
    _,early,links,_,features = zip(*rows)
    return truth,np.asarray(idx),np.asarray(features,dtype='f'),np.asarray(early,bool),np.asarray(links)=='verified'


def outcomes(data,model):
    meta,idx,x,early,verified = data
    seed,profile,amount,aircraft = meta
    _,camera,interval = decisions(x,model)
    selected = first(idx,camera,len(seed))
    raw = selected>=0
    pick = np.maximum(0,selected)
    original = x[pick,1]
    truth = np.where(early[pick],0.,amount)
    l,c,h = interval[pick].T
    miss = np.where(raw,np.maximum(l-truth,truth-h),-np.inf)
    accepted = (raw & ~np.repeat(raw[::5],5) & verified[pick] & (truth*original>0.))
    return dict(seed=seed,profile=profile,amount=amount,aircraft=aircraft,raw=raw,
                accepted=accepted,miss=miss,lo=l,hi=h,estimate=c,original=original)


def padding(miss,level=.90):
    # Pool profiles. One worst error per group, excluding groups with no response.
    worst = np.max(np.reshape(miss,(-1,5)),axis=1)
    ordered = np.sort(worst[worst!=-np.inf])
    k = ceil(level*(len(ordered)+1))
    if not (np.isfinite(ordered).all() and 1<=k<=len(ordered)):
        raise ValueError('insufficient calibration data')
    return max(0.,float(ordered[k-1]))


def report(group,v,margin):
    n = int(group.sum())
    active = group & v['raw']
    shifted = group & (v['amount']!=0)
    clean = group & ~shifted
    ok = shifted & v['accepted']
    rawerr = abs(v['original']-v['amount'])
    err = abs(v['estimate']-v['amount'])
    right = v['estimate']*v['amount']>0
    accurate = ok & right & (err<=5.)
    base = ok & (rawerr<=5.)
    decided = active & ((v['lo']>margin) | (v['hi']<-margin))
    worst = v['miss'][group].reshape(-1,5).max(1)
    delta,se = paired(accurate[shifted].astype(float),base[shifted].astype(float),v['seed'][shifted])
    return dict(controls=n//5,false=int((active & clean).sum()),false_excluding_zero=int((decided & clean).sum()),
                n=int(shifted.sum()),signed=int(ok.sum()),within5=int(base.sum()),adjusted5=int(accurate.sum()),
                gain_pp=delta,gain_se=se,error_p50=median(rawerr[ok]),adjusted_error_p50=median(err[ok]),
                supported5=int((accurate & decided).sum()),responses=int(active.sum()),
                covered_raw=int((active & (v['miss']<=0.)).sum()),covered=int((active & (v['miss']<=margin)).sum()),
                pad=round(margin,5),width_p50=median((v['hi']-v['lo'])[active]+2.*margin),
                groups=int((worst!=-np.inf).sum()),missed_groups=int((worst>margin).sum()))


def audit(calibration,test,models):
    for key,m in models.items():
        margin = padding(outcomes(calibration,m)['miss'])
        m['pad_m'] = margin
        v = outcomes(test,m)
        for kind in ('both',*sorted(set(v['aircraft']))):
            include = np.ones(len(v['raw']),bool) if kind=='both' else v['aircraft']==kind
            for p in STRESS:
                mask = include & (v['profile']==p)
                yield dict(method=key,aircraft=kind,profile=p,**report(mask,v,margin))


def run(bank,other,path,dest):
    source = load(path)
    models = {k:source[k] for k in ('fusion','mixed','continuous')}
    models.update(balanced(bank,other))
    calibration = pool(extra(other,'interval'),False)
    test = pool(extra(other,'validation'),True)
    table = list(audit(calibration,test,models))
    dest.mkdir(exist_ok=False)
    with (dest/'validation.csv').open('x',encoding='utf8',newline='') as f:
        out = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(table)
    with (dest/'models.json').open('x',encoding='utf8') as f:
        json.dump(dict(features=FEATURES,models=models),f,default=lambda a:a.tolist(),
                  allow_nan=False,separators=(',',':'))
        f.write('\n')
    export(models,dest/'camera.json')


def export(models,path):
    # No recordings, identities, training examples or labels in the replay bundle.
    with path.open('x',encoding='utf8') as f:
        json.dump(dict(features=FEATURES,models={'continuous':models['continuous']}),f,
                  default=lambda a:a.tolist(),allow_nan=False,indent=1)
        f.write('\n')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ('bank','other','model','dest'):
        cli.add_argument(key,type=Path)
    args = cli.parse_args()
    run(args.bank,args.other,args.model,args.dest)
