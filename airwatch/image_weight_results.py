"""Compare distance errors at the same first alert on sparse synthetic measurements."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_weight as model
from . import image_geometry_trials as repeat
from .bridge_mix_results import differences
from .receiver_results import save

sparse = model.sparse
CHANNELS = ('complete','half','loss','quarter','burst','rough','jump')
SIDES = ('forward','backward')


def decisions(ds,tags,spec,detector):
    arms = {(method,name):[] for method in sparse.METHODS for name in model.ESTIMATES}
    for idx,t,a,b,labels,y in sparse.comparisons(ds,tags,'bridge'):
        screens = model.geometry.screens(a,b,detector['weights'])
        estimates = model.estimates(a,b,spec['weights'])
        for method,policy in sparse.METHODS.items():
            valid,z,_ = screens[method]
            cut = detector['cuts'][method][policy]
            for name,v in estimates.items():
                choice = sparse.report.first(len(ds[1]),idx,(valid,z,v),labels,y,method,cut,t)
                arms[method,name].append(choice)
    return arms


def summarize(out,ref,mask):
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    def variables(result):
        return {s:result[s]['precise'] for s in SIDES}
    row = differences(variables(out),variables(ref),mask)
    row['control'] = int((out['control']&mask).sum())
    for side in SIDES:
        a,b = out[side],ref[side]
        for field in ('supported','issued','time','wrong'):
            if not np.array_equal(a[field],b[field]):
                raise ValueError('inconsistent first decision')
        valid = a['supported']&mask
        err = a['err'][valid]
        row[side+'_supported'] = len(err)
        row[side+'_wrong'] = int((a['wrong']&mask).sum())
        row[side+'_precise'] = int((a['precise']&mask).sum())
        row[side+'_mae_m'] = round(float(err.mean()),4) if len(err) else ''
        row[side+'_p95_m'] = round(float(np.percentile(err,95)),4) if len(err) else ''
        change = blocks(valid*(a['err']-b['err']))
        row[side+'_change_m'],row[side+'_change_se'] = sparse.report.ratio(change,100.*blocks(valid))
    return row


def evaluate(root,spec):
    detector = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))
    ds = repeat.data(root,name=repeat.WEIGHT)
    with repeat.registered(repeat.WEIGHT) as split:
        groups = list(sparse.report.masks(split))
    rows = []
    for channel in CHANNELS:
        tags = sparse.channel(ds,channel,salt=model.TEST_SALT)
        results = {k:sparse.report.outcomes(v) for k,v in decisions(ds,tags,spec,detector).items()}
        for (method,name),out in results.items():
            ref = results[method,'original']
            for group,mask in groups:
                if group not in ('all','A320neo','DA62') and channel not in ('complete','half','loss'):
                    continue
                rows.append(dict(channel=channel,method=method,estimate=name,subset=group,
                                 **summarize(out,ref,mask)))
        print(channel,len(rows),flush=True)
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out.exists():
        p.error('choose a fresh path')
    spec = model.validate(json.loads(a.model.read_text()))
    save(a.out,evaluate(a.root,spec))
