"""Aggregate signed clock errors and compare the same KDAB windows."""
from collections import defaultdict

import numpy as np

from .pixel_clock import CODES,EXTRA,ARMS,DRAWS,evaluate
from .turn_study import unpack


def metrics(x):
    if not len(x):
        return {k:None for k in ('horizontal_m','p95_m','height_m','speed_mps')}
    h=np.linalg.norm(x[:,:2],axis=1)
    return dict(horizontal_m=round(float(np.mean(h)),5),p95_m=round(float(np.quantile(h,.95)),5),
                height_m=round(float(np.mean(np.abs(x[:,2]))),5),
                speed_mps=round(float(np.mean(np.abs(x[:,3]))),5))


def load(db,ids,case,arm):
    query="""SELECT id,code,residual,direction FROM measurements WHERE scenario=? AND arm=?"""
    panel={i:(unpack(c,(DRAWS,12),'u1'),unpack(x,(DRAWS*3,4),'<f8'),
              unpack(y,(DRAWS*3,2),'<f8')) for i,c,x,y in db.execute(query,(case,arm))}
    if sorted(panel)!=sorted(ids):
        raise ValueError('different scored takes')
    return panel


def summary(current,reference,ids,donors):
    def merge(data,index):
        return tuple(np.concatenate(x) for x in zip(*(data[i] for i in index),strict=True))
    codes,x,y=merge(current,ids)
    _,old,prior=merge(reference,donors)
    events=evaluate(x,y)
    ref=evaluate(old,prior)
    matched=events['available']&ref['available']
    result=dict(recordings=len(ids),scheduled=len(x),
                **{'packets_'+name:int((codes==j).sum()) for j,name in enumerate(CODES)},
                **{k:int(v.sum()) for k,v in events.items()},
                **metrics(x[events['available']]),matched=int(matched.sum()),
                gained=int((events['available']&~ref['available']).sum()),
                lost=int((ref['available']&~events['available']).sum()))
    for prefix,values,obs in [('paired',events,x),('prior',ref,old)]:
        result.update({prefix+'_'+k:int((v&matched).sum()) for k,v in values.items() if k!='available'})
        result.update({prefix+'_'+k:v for k,v in metrics(obs[matched]).items()})
    return result


def collect(db,stop):
    groups=defaultdict(list)
    sources={}
    info={}
    for i,g,rig,model,sky,source,overlap in db.execute(
            'SELECT id,passage,rig,model,sky,source,overlap FROM takes ORDER BY id'):
        for s in ('all',sky):
            groups[rig,model,s].append(i)
            if overlap and rig=='fixed':
                groups['paired_fixed',model,s].append(i)
        if (rig,model,source) in sources:
            raise ValueError('duplicate exposure')
        sources[rig,model,source]=i
        info[i]=g,source
    if len(info)!=125:
        raise ValueError('expected original 125 recordings')
    for case in EXTRA:
        for arm in ARMS:
            stop()
            current=load(db,info,case,arm)
            if arm=='shared':
                base=current
            for (rig,model,sky),ids in groups.items():
                labels=dict(rig=rig,model=model,sky=sky,scenario=case,arm=arm,
                            passages=len({info[i][0] for i in ids}))
                yield dict(**labels,reference='shared',**summary(current,base,ids,ids))
                if rig=='moving' or (rig=='fixed' and model=='bundled'):
                    other=[sources['fixed','guarded',info[i][1]] for i in ids]
                    if any(info[i]!=info[j] for i,j in zip(ids,other,strict=True)):
                        raise ValueError('unmatched flight')
                    yield dict(**labels,reference='fixed_guarded',**summary(current,current,ids,other))
