"""Replay 1 Hz comparisons against measured live camera delivery times."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .live_audit import verify, px
from .live_pair import assess, HZ
from .live_group_audit import replay

MODES=('wait','latest','project','hold100')


def dispatch(timing,est,mode):
    """Select only solutions completed by each observed query's deadline.

    Wait scores just the exact exposure, without a deadline. Other policies
    never move data backwards. Prediction uses simulation time, eligibility
    uses the actual wall clock. Absent query ticks remain unscored.
    """
    if mode not in MODES:
        raise ValueError('unknown deadline policy')
    assess(timing)
    xyz,v,ok,wrong=est
    wall={s:(start,done) for s,_,start,_,_,done in timing}
    q=px.pair.replay.QUERIES
    slots=np.rint(q*HZ).astype(int)
    present=np.isin(slots,list(wall))
    if np.any(ok&~present):
        raise ValueError('solution for a missing exposure')
    out=np.full((len(q),2,3),np.nan)
    age=np.full(len(q),np.nan)
    flags=np.zeros(len(q),bool)
    sources=np.flatnonzero(ok)
    finished=np.array([wall[slots[j]][1] for j in sources])
    for j in np.flatnonzero(present):
        if mode=='wait':
            if not ok[j]:
                continue
            index=j
        else:
            deadline=wall[slots[j]][0]+(.10 if mode=='hold100' else 0.)
            i=np.searchsorted(finished,deadline,side='right')-1
            i=min(i,np.searchsorted(sources,j,side='right')-1)
            if i<0:
                continue
            index=sources[i]
        elapsed=q[j]-q[index]
        if not 0.<=elapsed<=.25:
            continue
        age[j]=elapsed
        out[j,0]=xyz[index]+v[index]*(elapsed if mode in ('project','hold100') else 0.)
        out[j,1]=v[index]
        flags[j]=wrong[index]
    return (out[:,0],out[:,1],np.isfinite(age),flags),age


def select_motion(traces):
    """Exploratory designation of a single fast-moving aircraft.

    Three consecutive 10 Hz fits above the threshold, with no other fast
    estimate at that slot. Never change the designation or backfill it.
    """
    streak={k:0 for k in traces}
    for s in range(60,181,3):
        active=[]
        for key,series in traces.items():
            pred=series.get(s,{}).get('prediction')
            if pred is not None and np.linalg.norm(pred[1,:2])>=15.:
                active.append(key)
                streak[key]+=1
            else:
                streak[key]=0
        if len(active)==1 and streak[active[0]]>=3:
            return active[0],s
    return None,None


def fast(base):
    data=json.loads((base/'live.json').read_text())
    group,traces=replay(data)
    key,end=select_motion(traces)
    q=px.pair.replay.QUERIES
    result=np.full((len(q),2,3),np.nan)
    wrong=np.zeros(len(q),bool)
    if key is not None:
        for j,s in enumerate(np.rint(q*HZ).astype(int)):
            pred=traces[key].get(s,{}).get('prediction')
            if pred is not None and s>=end:
                result[j]=pred
        obj=group.tracks[key]
        fleet,start,actor=px.reference(base.name.split('_')[0])[:3]
        def good(i):
            rows=[(r[0]/HZ,r[1+i]) for r in obj.matches]
            return px.proximity((group.lenses[i],rows,{}),fleet,start,actor)
        bad=~(good(0)&good(1))
        t=np.asarray([s/HZ for s,_,_ in obj.matches])
        wrong=((t<=q[:,None])&(t-q[:,None]>=-2.)&bad).any(axis=1)
    return result[:,0],result[:,1],np.isfinite(result[:,0,0]),wrong


def evaluate(base,selection='single'):
    result,est,timing,(start,actor,pos,truth)=verify(base)
    if selection=='fast':
        est=fast(base)
    elif selection!='single':
        raise ValueError('unknown selector')
    along,right=px.pair.basis()
    draw=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    for mode in MODES:
        output,age=dispatch(timing,est,mode)
        stats=px.pair.measure(output,truth,along,right)
        batch=tuple(a[None] for a in output)
        for aged in (False,True):
            report=px.pair.reports(pos,start,draw,aged)
            yield dict(shot=result['shot'],sky=result['sky'],take=result['take'],
                       selection=selection,mode=mode,aged=int(aged),prior=int((age>0.).sum()),
                       **stats,**px.pair.score(batch,draw,report,along))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    rows=[r for base in args.trials for key in ('single','fast') for r in evaluate(base,key)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
