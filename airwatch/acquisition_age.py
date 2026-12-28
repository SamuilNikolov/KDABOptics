"""Age sensitivity on the exploratory moving-target selection, intact streams."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .age_trials import count, interval, bounds, MODES
from .stereo_acquisition import estimate, treatment, audit, px


def evaluate(base):
    shot,sky,take=base.name.split('_')
    tracks=[px.read(base/i) for i in '01']
    if tracks[0][2]['profile']!=tracks[1][2]['profile']:
        raise ValueError('mixed detector profiles')
    cameras=[treatment(c,'intact',i) for i,c in enumerate(tracks)]
    end,(first,linked),(xyz,v,ok,spans)=estimate(*cameras,'moving')
    fleet,start,actor,pos,_=px.reference(shot)
    post=np.array([s>=(end or 480)/30. for s,_ in linked[1]],bool)
    near,_=audit(first,linked,fleet,start,actor,post)
    wrong=(spans&~near).any(axis=1)
    along=px.pair.basis()[0]
    draw=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,q,keep,age=draw[:4]
    speed=v[q]@along
    usable=keep&ok[q]&(speed>=8.)
    suspect=(wrong[q]&usable).any(axis=1)
    jitter=np.random.default_rng(54171).uniform(-1.,1.,age.shape)
    for aged in (0,1):
        reports=px.pair.reports(pos,start,draw,aged)
        delta=(reports-xyz[q])@along
        for mode in MODES:
            observed=None
            if mode in ('ms200','ms050'):
                # Hypothetical independent metadata channel per trial.
                observed=aged*age+(.2 if mode=='ms200' else .05)*jitter
            lo,hi=interval(delta,speed,t,usable,*bounds(mode,observed))
            yield dict(shot=shot,sky=sky,take=take,aged=aged,mode=mode,
                       **count(lo,hi,suspect))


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
