"""Replay matched 1 Hz position epochs with zero fills, clock steps and missing tags."""
import argparse
import csv
from functools import lru_cache
from pathlib import Path

import numpy as np

from .age_provenance import Calibration,Tags,compare,decode,pack
from .timing_hint_trials import optics,px,audit,summarize

CASES=('fresh','jitter','missing','reset','mixed','other_key','receipt','restart',
       'silent_restart','false_valid','tight','loose','unbounded')
METHODS=('blind','literal','independent','shared','required')


@lru_cache(maxsize=4)
def histories(n,seed=374):
    """Only metadata enters decode. Position ages are retained separately for simulation."""
    rng=np.random.default_rng(seed)
    size=(n,10)
    age=rng.uniform(0.,.8,size)
    bias=rng.uniform(-.3,.3,(n,1))
    noise=rng.uniform(-1.,1.,size)
    late=np.broadcast_to(np.arange(10)>=5,size)
    dropped=rng.random(size)<.5
    mixed=(rng.random(size)<.3)&late
    results={}
    for name in CASES:
        jitter={'tight':.02,'loose':.10}.get(name,.05)
        actual=age.copy()
        if name=='fresh':
            actual[:]=0.
        if name in ('restart','silent_restart'):
            actual[:]=.4
        if name in ('reset','false_valid'):
            actual[:,:5]=0.
            actual[:,5:]=.7
        shift=np.where(late,.20,-.20) if name in ('restart','silent_restart') else bias
        observed=actual+shift+jitter*noise
        if name in ('fresh','reset','false_valid','mixed','receipt','other_key'):
            observed=actual+jitter*noise
        if name=='fresh':
            observed[:]=0.
        if name in ('reset','false_valid','receipt','other_key'):
            observed[late]=0.
        if name=='mixed':
            observed[mixed]=0.
        cal={('local',i):Calibration('local',i,jitter,.30) for i in (0,1)}
        packed=[]
        for row in range(n):
            readings=[]
            for k in range(10):
                key=str(k)
                snapshot=2.+k+4.*(k>=5)
                invalid=(name=='mixed' and mixed[row,k]) or (name=='reset' and k>=5)
                tag=dict(sample=key,epoch=float(snapshot-observed[row,k]),
                         valid=not invalid,clock='local',generation=int(name=='restart' and k>=5),
                         source='position_epoch')
                if name=='other_key' and k>=5:
                    tag['sample']='unrelated'
                if name=='receipt' and k>=5:
                    tag['source']='arrival'
                if name=='unbounded':
                    tag['generation']=2
                if name=='missing' and dropped[row,k]:
                    tag=None
                    observed[row,k]=np.nan
                readings.append(decode(key,snapshot,tag,cal))
            packed.append(pack(readings))
        tags=Tags(*(np.stack([getattr(p,key) for p in packed])
                    for key in ('age','group','jitter','bias')))
        literal=Tags(np.clip(observed,0.,.8),np.isfinite(observed).astype(int),
                     np.full(size,.05),np.zeros(size))
        results[name]=(actual,tags,literal)
    return results


def windows(base):
    shot,sky,take=base.name.split('_')
    end,(first,linked),(xyz,v,ok,spans)=optics(base)
    fleet,start,actor,pos,_=px.reference(shot)
    post=np.array([s>=(end or 480)/30. for s,_ in linked[1]],bool)
    near,_=audit(first,linked,fleet,start,actor,post)
    wrong=(spans&~near).any(axis=1)
    along=px.pair.basis()[0]
    t,q,keep,_,noise=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')[:5]
    if t.shape!=(256,10) or not np.all((t[:,:5]<6.7)&(t[:,5:]>9.3)):
        raise ValueError('unexpected report schedule')
    speed=v[q]@along
    usable=keep&ok[q]&(speed>=8.)
    cohort='six' if shot in ('trainer','roll42','crossing') else 'earlier'
    for case,(age,tags,literal) in histories(len(t)).items():
        report=pos(start+(t-age).ravel()).reshape(noise.shape)+noise
        delta=(report-xyz[q])@along
        info=dict(cohort=cohort,shot=shot,sky=sky,take=take,case=case)
        yield info,age,tags,literal,delta,speed,t,usable,wrong[q],keep


def evaluate(base):
    for info,_,tags,literal,delta,speed,t,usable,wrong,_ in windows(base):
        for method in METHODS:
            inputs=literal if method=='literal' else tags
            mode='independent' if method=='literal' else method
            result=compare(delta,speed,t,usable,inputs,mode=mode)
            active=usable&(inputs.group>0) if mode=='required' else usable
            suspect=(wrong&active).any(axis=1)
            yield dict(**info,method=method,
                       usable=int(usable.sum()),trusted=int((usable&(tags.group>0)).sum()),
                       **summarize(result,suspect))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',nargs='+',type=Path)
    args=p.parse_args()
    if len(set(b.name for b in args.trials))!=len(args.trials):
        p.error('duplicate trials')
    rows=[r for base in args.trials for r in evaluate(base)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
