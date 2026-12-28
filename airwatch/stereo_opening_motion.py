"""Replay causal 3D motion after the opening track selection window."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .joint_pair import px, opening, lock
from .stereo_stream import causal


def motion(first,linked):
    """Return frozen position and velocity plus support spans for auditing."""
    a,left,_=first
    b,right,_=linked
    queries=px.pair.replay.QUERIES
    result=np.full((len(queries),2,3),np.nan)
    spans=np.zeros((len(queries),len(right)),bool)
    if right:
        original=dict(left)
        t=np.array([s for s,_ in right])
        u=a.rays([original[s]['anchor_px'] for s in t])[0]
        v=b.rays([r['anchor_px'] for _,r in right])[0]
        points=px.pair.intersect(a.eye,u,b.eye,v)
        if not points.valid.all():
            raise ValueError('invalid correspondence')
        for j,q in enumerate(queries):
            mask=(t<=q)&(t-q>=-2.)
            if not mask.any():
                continue
            prediction=causal(t[mask],points.midpoint[mask],q)
            if prediction is not None:
                result[j]=prediction
                spans[j]=mask
    return result[:,0],result[:,1],np.isfinite(result[:,0,0]),spans


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    a,b=[px.read(base/i,profile) for i in '01']
    if a[2]['profile']!=b[2]['profile']:
        raise ValueError('mixed detector profiles')
    initial=a[2]['selected']
    choices={'original':(initial,None) if initial is not None else None,'joint':opening(a,b)}
    frozen={}
    for mode,key in choices.items():
        selected=lock(a,b,key)
        frozen[mode]=selected,motion(*selected)
    fleet,start,actor,pos,truth=px.reference(shot)
    along,right=px.pair.basis()
    draw=px.pair.replay.randomize('interval_1_'+actor,'evaluation')
    for mode,((first,linked),(xyz,v,ok,spans)) in frozen.items():
        good=dict(zip([s for s,_ in first[1]],px.proximity(first,fleet,start,actor)))
        near=px.proximity(linked,fleet,start,actor)&np.array([good[t] for t,_ in linked[1]],bool)
        wrong=(spans&~near).any(-1)
        stats=px.pair.measure((xyz,v,ok,wrong),truth,along,right)
        for aged in (False,True):
            reports=px.pair.reports(pos,start,draw,aged)
            batch=(xyz[None],v[None],ok[None],wrong[None])
            yield dict(shot=shot,sky=sky,take=take,profile=a[2]['profile'],
                       mode=mode,aged=int(aged),**stats,**px.pair.score(batch,draw,reports,along))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    rows=[r for base in args.trials for r in evaluate(base)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
