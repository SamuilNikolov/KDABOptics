"""Held-out geometry, clock and same-release displacement comparisons at 1 Hz."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_epoch_results as report
from . import image_geometry as model
from . import image_geometry_trials as repeat
from .receiver_results import save

SIDES = model.epoch.ARM[1:]


def predictions(ds,spec,source):
    arms = {}
    for index,_,choices,verified,y in model.batches(ds,source,spec['weights']):
        for method,screen in choices.items():
            for policy,cut in spec['cuts'][method].items():
                entry = report.first(len(ds[1]),index,screen,verified,y,method,cut,ds[3][:,0])
                arms.setdefault((method,policy),[]).append(entry)
    return {key:report.outcomes(items) for key,items in arms.items()}


def paired(out,ref):
    row = report.changes(out,ref)
    for side in SIDES:
        a,b = out[side],ref[side]
        same = a['supported']&b['supported']&(a['time']==b['time'])
        def blocks(x):
            return (x*same).reshape(10,-1).sum(1)
        row[side+'_same'] = int(same.sum())
        delta = blocks(a['err']-b['err'])
        row[side+'_mae_change_m'],row[side+'_mae_change_se'] = report.ratio(
            delta,100.*blocks(same))
    return row


def evaluate(root,spec):
    tables,pairs = [],[]
    for panel in ('explore','repeat'):
        if panel=='repeat':
            with repeat.registered() as split:
                groups = list(report.masks(split))
            ds = repeat.data(root)
        else:
            ds = model.epoch.study.data(root,'test')
            groups = list(report.masks())
        for source in (model.CLOCKS if panel=='repeat' else ('ms50',)):
            values = predictions(ds,spec,source)
            for (method,policy),out in values.items():
                keys = dict(panel=panel,clock=source,method=method,policy=policy)
                for subset,mask in groups:
                    if source!='ms50' and subset not in ('all','A320neo','DA62'):
                        continue
                    tables.append(dict(**keys,subset=subset,**report.summarize(out,mask)))
                for ref,cal in (('g15','nominal'),('g06','nominal'),('logistic',policy)):
                    pairs.append(dict(**keys,reference=ref,reference_policy=cal,
                                      **paired(out,values[ref,cal])))
            print(panel,source,len(tables),flush=True)
        del ds
    return tables,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,table in zip((a.out,a.pairs),evaluate(a.root,spec),strict=True):
        save(path,table)
