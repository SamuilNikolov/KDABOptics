"""Replay multi-aircraft decisions and audit optical identities after inference."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from optics import lens_from_record
from .live_group import GroupTracker
from .live_pair import HZ, px


def check_output(saved,observed):
    if len(saved)!=len(observed):
        raise ValueError('group cardinality changed')
    for r,p in zip(saved,observed,strict=True):
        if (tuple(r['key'])!=p['key'] or r['matched']!=p['matched']
                or r['label']!=p['label'] or (r['prediction'] is None)!=(p['prediction'] is None)):
            raise ValueError('group vote changed')
        if r['prediction'] is not None:
            np.testing.assert_allclose(r['prediction'],p['prediction'],atol=1.e-5)


def replay(data):
    meta=dict(edge=data['summary']['edge'],cameras=data['cameras'])
    group=GroupTracker(*[lens_from_record(meta,i,True) for i in (0,1)])
    traces={}
    for r in data['samples']:
        outputs=group.step(r['slot'],*r['views'])
        if data['summary'].get('group',False):
            check_output(r['group'],outputs)
        for p in outputs:
            traces.setdefault(p['key'],{})[r['slot']]=p
    return group,traces


def evaluate(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete capture')
    data=json.loads((base/'live.json').read_text())
    shot,sky,take=base.name.split('_')
    group,traces=replay(data)
    yield from score(shot,sky,take,data,group,traces)


def score(shot,sky,take,data,group,traces):
    """Attach reference subjects after all optical decisions have been made."""
    fleet,start,actor=px.reference(shot)[:3]
    info=dict(shot=shot,sky=sky,take=take,online=int(data['summary'].get('group',False)),
              locks=len(group.tracks))
    if not group.tracks:
        yield dict(**info,rank=0,subject='none',intended=0,opening=0,near_opening=0,
                   matched=0,near=0,other=0,labels=0,correct=0,solved=0,unsupported=0)
    for rank,(key,stream) in enumerate(group.tracks.items(),1):
        slots=np.array([s for s,_,_ in stream.matches])
        post=slots>=stream.lock_slot
        def side(i):
            return group.lenses[i],[(r[0]/HZ,r[1+i]) for r in stream.matches],{}
        support={name:px.proximity(side(0),fleet,start,name)&px.proximity(side(1),fleet,start,name)
                 for name in fleet.at(np.array([start]))}
        # A name is assigned for auditing only. Never use the late measurements
        # to decide which simulated subject should get credit.
        candidates=[name for name,near in support.items() if near[~post].mean()>=.8]
        name=candidates[0] if len(candidates)==1 else 'unknown'
        same=support.get(name,np.zeros_like(post))
        other=np.any(list(support.values()),axis=0)&~same
        labels=[traces[key][s]['label'] for s in slots[post]]
        solved=[s for s,r in traces[key].items() if r['prediction'] is not None]
        unsupported=0
        for s in solved:
            span=(slots<=s)&(slots/HZ-s/HZ>=-2.)
            unsupported+=int(not span.any() or not same[span].all())
        yield dict(**info,rank=rank,subject=name,intended=int(name==actor),
                   opening=int((~post).sum()),near_opening=int(same[~post].sum()),
                   matched=int(post.sum()),near=int(same[post].sum()),other=int(other[post].sum()),
                   labels=sum(v is not None for v in labels),
                   correct=sum(bool(g) and v==name for g,v in zip(same[post],labels,strict=True)),
                   solved=len(solved),unsupported=unsupported)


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
