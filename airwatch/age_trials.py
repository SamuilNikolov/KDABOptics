"""Fixed-threshold sensitivity study on two rendered KDAB views."""
import argparse
from collections import Counter
import csv
from pathlib import Path

import numpy as np

from .age_interval import bounds, interval, decisions
from . import pixel_audit as px

MODES=('point','unknown','either','ms200','ms050')


def pair_counts(a,b,linked):
    """Audit optical ambiguity before the uniqueness rule, without truth."""
    slots=[dict(slot=s['slot'],detections=[o])
           for s in b[2]['samples'] for o in s['detections']]
    counts=Counter()
    # Evaluate each rank separately so matches at the same time cannot
    # suppress each other. Verify against the actual selected slots.
    batches=[]
    last={}
    for s in slots:
        i=last.get(s['slot'],0)
        last[s['slot']]=i+1
        if i==len(batches):
            batches.append([])
        batches[i].append(s)
    for batch in batches:
        subset=b[0],[],dict(samples=batch)
        counts.update(t for t,_ in px.matched(a,subset)[1])
    unique={t for t,n in counts.items() if n==1}
    if unique!={t for t,_ in linked[1]}:
        raise ValueError('pairing audit disagrees with tracker')
    ambiguous=sum(n>1 for n in counts.values())
    return dict(primary=len(a[1]),no_pair=len(a[1])-len(counts),
                ambiguous=ambiguous,unique=len(unique))


def predict(tracks):
    """Freeze optical estimates before loading any simulator states."""
    a,b=tracks
    linked=px.matched(a,b)
    basic=px.estimate(a,b)
    sparse=px.synchronized(a,linked,px.pair.replay.QUERIES,guard=True)
    return linked,basic,sparse


def check_tracks(tracks,fits,fleet,start,actor):
    """Association flags affect scoring only. Never choose by labels."""
    a,b=tracks
    linked,basic,sparse=fits
    flagged=px.suspect(a,fleet,start,actor,'anchor')|px.suspect(b,fleet,start,actor,'anchor')
    u,ka=px.grid(*a[:2],'anchor')
    v,kb=px.grid(*b[:2],'anchor')
    valid=ka&kb&px.pair.intersect(a[0].eye,u,b[0].eye,v).valid
    wrong=np.lib.stride_tricks.sliding_window_view(
        flagged&valid,2*px.pair.RADIUS+1).any(-1)
    xyz,vel,ok,_=basic
    yield 'anchor',(xyz[0],vel[0],ok[0],wrong)
    keep=dict(zip([s for s,_ in a[1]],px.proximity(a,fleet,start,actor)))
    good=px.proximity(linked,fleet,start,actor)&np.array([keep[s] for s,_ in linked[1]],bool)
    x,v,ok,spans=sparse
    yield 'guard',(x,v,ok,(spans&~good).any(-1))


def count(lo,hi,suspect):
    ctrl=decisions(lo,hi)
    plus=decisions(lo+40.,hi+40.)
    minus=decisions(lo-40.,hi-40.)
    valid=~ctrl['missing']
    def n(x):
        return int(np.sum(x))
    return dict(trials=valid.size,scored=n(valid),suspect=n(valid&suspect),
                alerts=n(ctrl['ahead']|ctrl['behind']),
                resolved_clear=n(ctrl['inside']),unresolved=n(ctrl['unresolved']),
                ahead_hits=n(plus['ahead']&~suspect),behind_hits=n(minus['behind']&~suspect),
                ahead_unresolved=n(plus['unresolved']),behind_unresolved=n(minus['unresolved']),
                wrong_direction=n(plus['behind'])+n(minus['ahead']),
                covers_shift=n(valid&(lo<=0.)&(hi>=0.)),
                all_within_10m=n(valid&~suspect&(lo>=-10.)&(hi<=10.)),
                midpoint_within_10m=n(valid&~suspect&(np.abs(lo+hi)<=20.)),
                sum_width_m=round(float((hi-lo)[valid].sum()),4))


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    tracks=[px.read(base/i,profile) for i in '01']
    if tracks[0][2]['profile']!=tracks[1][2]['profile']:
        raise ValueError('mixed detector profiles')
    fits=predict(tracks)
    audit=pair_counts(*tracks,fits[0])
    fleet,start,actor,pos,truth=px.reference(shot)
    along,right=px.pair.basis()
    # Same report draws across all conditions of an aircraft. New draws
    # relative to the original paired replay.
    draw=px.pair.replay.randomize('interval_1_'+actor,'evaluation')
    t,q,keep,age=draw[:4]
    jitter=np.random.default_rng(54171).uniform(-1.,1.,age.shape)
    for method,est in check_tracks(tracks,fits,fleet,start,actor):
        xyz,v,ok,wrong=est
        stats=px.pair.measure(est,truth,along,right)
        speed=v[q]@along
        usable=keep&ok[q]&(speed>=8.)
        suspect=(wrong[q]&usable).any(axis=1)
        for aged in (False,True):
            reports=px.pair.reports(pos,start,draw,aged)
            delta=(reports-xyz[q])@along
            for mode in MODES:
                observed=None
                if mode in ('ms050','ms200'):
                    # Hypothetical extra timing channel. Do not treat the
                    # simulated measurement as available on a real feed.
                    scale=.05 if mode=='ms050' else .20
                    observed=age*int(aged)+scale*jitter
                lo,hi=interval(delta,speed,t,usable,*bounds(mode,observed))
                yield dict(shot=shot,sky=sky,take=take,profile=tracks[0][2]['profile'],
                           method=method,aged=int(aged),mode=mode,**audit,**stats,
                           **count(lo,hi,suspect))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    p.add_argument('--profile',choices=('auto','guarded','bundled'),default='auto')
    args=p.parse_args()
    if len(set(x.resolve() for x in args.trials))!=len(args.trials):
        p.error('duplicate capture')
    rows=[r for base in args.trials for r in evaluate(base,args.profile)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


if __name__=='__main__':
    main()
