"""Exploratory cross-check of joint visual votes with independent wing edges."""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

from . import wing_trials as wings
from .joint_pair import opening,lock,project,veto,vote

RULES=('visual','conflict','require','stable')


def resolve(visual,edges,rule):
    if rule not in RULES:
        raise ValueError('unknown confirmation rule')
    if visual not in wings.TWINS or rule=='visual':
        return visual
    if rule=='conflict':
        return visual if edges[0] in (None,visual) else None
    if rule=='require':
        return visual if edges[0]==visual else None
    return visual if all(e==visual for e in edges) else None


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    px=wings.px
    a,b=[px.read(base/i,profile) for i in '01']
    if a[2]['profile']!=b[2]['profile']:
        raise ValueError('mixed profiles')
    first,linked=lock(a,b,opening(a,b))
    pairs,widths=project(first,linked)
    data=wings.extract(base,first,linked) if pairs else None
    labels={}
    for (t,r),objects,w in zip(linked[1],pairs,widths,strict=True):
        labels[round(30*t)]=(r['track'],*(veto(o['model'],*w,'upper') for o in objects))
    policies=[wings.decide(data,labels,k) for k in ('edge','minus2','plus2')]
    predictions={rule:[resolve(vote(left,right),[model[s] for model in policies],rule)
                       for s,(_,left,right) in labels.items()] for rule in RULES}
    fleet,start,actor=px.reference(shot)[:3]
    good=dict(zip([t for t,_ in first[1]],px.proximity(first,fleet,start,actor)))
    valid=px.proximity(linked,fleet,start,actor)&np.array([good[t] for t,_ in linked[1]],bool)
    for rule,pred in predictions.items():
        correct=sum(bool(ok) and m==actor for m,ok in zip(pred,valid,strict=True))
        held=pred.count(None)
        yield dict(shot=shot,sky=sky,take=take,profile=a[2]['profile'],rule=rule,
                   slots=420,paired=len(pred),near=int(valid.sum()),correct=correct,
                   wrong=len(pred)-held-correct,withheld=held,unpaired=420-len(pred))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    cv2.setNumThreads(1)
    rows=[]
    for base in args.trials:
        if any((x/'STOP').exists() for x in (base,base.parent.parent,base.parent.parent.parent)):
            raise InterruptedError('study stopped')
        rows.extend(evaluate(base))
    with args.csv.open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
