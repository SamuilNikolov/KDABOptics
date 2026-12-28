"""Measure conservative type vetoes on independently associated image pairs."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .geometry import incompatible
from .recordings import MODELS, SPAN
from . import pixel_audit as px


def veto(model,width_a,width_b,rule):
    """Keep a label or withhold it. Never infer another class from size."""
    if rule not in ('raw','upper','strict'):
        raise ValueError('unknown veto rule')
    if model is None or rule=='raw':
        return model
    if not np.isfinite([width_a,width_b]).all() or min(width_a,width_b)<=0:
        return None
    key=MODELS.index(model)
    rejected=(min(width_a,width_b)>1.25*SPAN[key] if rule=='upper'
              else incompatible(key,.5*(width_a+width_b)))
    return None if rejected else model


def project(first,linked):
    """Two apparent transverse extents from one stereo midpoint."""
    a,left,_=first
    b,right,_=linked
    if not right:
        return [],[]
    index=dict(left)
    observations=[index[t] for t,_ in right]
    others=[o for _,o in right]
    u=a.rays([o['anchor_px'] for o in observations])[0]
    v=b.rays([o['anchor_px'] for o in others])[0]
    solution=px.pair.intersect(a.eye,u,b.eye,v)
    if not solution.valid.all():
        raise ValueError('expected valid optical pairs')
    def span(lens,objects):
        return np.linalg.norm(solution.midpoint-lens.eye,axis=-1)*np.array(
            [o['width_px'] for o in objects])/lens.f
    return list(zip(observations,others)),list(zip(span(a,observations),span(b,others)))


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    first,second=[px.read(base/i,profile) for i in '01']
    if first[2]['profile']!=second[2]['profile']:
        raise ValueError('mixed detector profiles')
    linked=px.matched(first,second)
    pairs,widths=project(first,linked)
    decisions={(eye,rule):[veto(objects[eye]['model'],*w,rule)
                           for objects,w in zip(pairs,widths,strict=True)]
               for eye in (0,1) for rule in ('raw','upper','strict')}
    fleet,start,actor=px.reference(shot)[:3]
    nearby=dict(zip([s for s,_ in first[1]],px.proximity(first,fleet,start,actor)))
    support=px.proximity(linked,fleet,start,actor)&np.asarray(
        [nearby[s] for s,_ in linked[1]],bool)
    for (eye,rule),labels in decisions.items():
        correct=sum(bool(ok) and model==actor for ok,model in zip(support,labels,strict=True))
        withheld=labels.count(None)
        yield dict(shot=shot,sky=sky,take=take,profile=first[2]['profile'],
                   eye=eye,rule=rule,slots=480,paired=len(labels),near=int(support.sum()),
                   correct=correct,withheld=withheld,wrong=len(labels)-correct-withheld)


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
