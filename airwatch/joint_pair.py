"""Secondary experiment. Pick a target using early two-camera support."""
import argparse
from collections import Counter
import csv
from pathlib import Path

import numpy as np

from . import pixel_audit as px
from .pair_labels import project, veto
from .wing_trials import vote


def choose(counts):
    """Require 30 simultaneous slots and a 3:2 margin over the runner-up."""
    rank=Counter(counts).most_common(2)
    if not rank or rank[0][1]<30 or (len(rank)>1 and 2*rank[0][1]<3*rank[1][1]):
        return None
    return rank[0][0]


def opening(a,b):
    """Use slots 0 through 59 only. Neither labels nor aircraft type are inputs."""
    left=[s for s in a[2]['samples'] if s['slot']<60]
    right=[s for s in b[2]['samples'] if s['slot']<60]
    keys={r['track'] for s in left for r in s['detections']}
    counts=Counter()
    for key in keys:
        rows=[(s['slot']/30.,r) for s in left for r in s['detections'] if r['track']==key]
        linked=px.matched((a[0],rows,{}),(b[0],[],dict(samples=right)))
        counts.update((key,o['track']) for _,o in linked[1])
    return choose(counts)


def lock(a,b,selection):
    """Score only subsequent slots. Never replace a lost identity."""
    if selection is None:
        return (a[0],[],{}),(b[0],[],{})
    rows=[(s['slot']/30.,r) for s in a[2]['samples'] if s['slot']>=60
          for r in s['detections'] if r['track']==selection[0]]
    first=a[0],rows,{}
    linked=px.matched(first,b)
    pairs=[(t,r) for t,r in linked[1] if selection[1] is None or r['track']==selection[1]]
    return first,(b[0],pairs,{})


def evaluate(base,profile='auto'):
    a,b=[px.read(base/i,profile) for i in '01']
    if a[2]['profile']!=b[2]['profile']:
        raise ValueError('mixed profiles')
    initial=a[2]['selected']
    alternatives={'original':(initial,None) if initial is not None else None,
                  'joint':opening(a,b)}
    frozen={}
    for name,choice in alternatives.items():
        first,linked=lock(a,b,choice)
        pairs,widths=project(first,linked)
        for rule in ('raw','upper'):
            labels=[vote(*[veto(o['model'],*w,rule) for o in objs])
                    for objs,w in zip(pairs,widths,strict=True)]
            frozen[name,rule]=first,linked,labels
    shot,sky,take=base.name.split('_')
    fleet,start,actor=px.reference(shot)[:3]
    for (mode,rule),(first,linked,labels) in frozen.items():
        a_ok=dict(zip([s for s,_ in first[1]],px.proximity(first,fleet,start,actor)))
        b_ok=px.proximity(linked,fleet,start,actor)
        support=np.array([a_ok[s] for s,_ in linked[1]],bool)&b_ok
        correct=sum(bool(ok) and m==actor for m,ok in zip(labels,support,strict=True))
        withheld=labels.count(None)
        yield dict(shot=shot,sky=sky,take=take,profile=a[2]['profile'],mode=mode,rule=rule,
                   slots=420,chosen=int(alternatives[mode] is not None),
                   paired=len(labels),near=int(support.sum()),correct=correct,
                   wrong=len(labels)-correct-withheld,withheld=withheld,
                   unpaired=420-len(labels))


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
