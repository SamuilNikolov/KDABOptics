"""Can a window estimate support a statement about the final report opportunity?"""
import numpy as np

from .sparse_epochs import readings
from .timing_hints import median

METHODS=('agree2','tag_gate','current_only','confirm','adjacent','either')
FAULTS=('verified','sparse','outage','last_early','last_late','shared')
MISSING=3
UNCERTAIN=2
CODES={-1:'behind',0:'inside',1:'ahead',2:'unresolved',3:'missing'}


def plans():
    yield 'baseline',0,5,(0,)*5
    for metres in (-40,-25,25,40):
        yield 'steady',metres,5,(metres,)*5
        for n in range(1,5):
            yield 'onset',metres,n,(0,)*(5-n)+(metres,)*n
            yield 'recovery',metres,n,(metres,)*(5-n)+(0,)*n


def auxiliary(age,z,prob,ok,fault):
    if fault not in FAULTS:
        raise ValueError('unknown timing treatment')
    if fault=='verified':
        return np.where(ok,age+.5+z*.05,np.nan)
    mode=fault if fault in ('shared','outage') else 'sparse'
    tag=readings(age,.5,z,prob,ok,mode)
    if fault in ('last_early','last_late'):
        tag[:,-1]+=.5 if fault=='last_early' else -.5
    return tag


def classify(lo,hi):
    if (np.any(np.isnan(lo)!=np.isnan(hi)) or np.any(lo>hi)
            or np.isinf(lo).any() or np.isinf(hi).any()):
        raise ValueError('malformed interval')
    return np.select([np.isnan(lo),hi<=-20.,lo>=20.,(lo>-20.)&(hi<20.)],
                     [MISSING,-1,1,0],default=UNCERTAIN)


def evaluate(residual,speed,ok,frame,primary,aux):
    """Work only on parent-supported windows. An unusable final report cannot vote."""
    d,v,ok,e,p,w=np.broadcast_arrays(np.asarray(residual,float),np.asarray(speed,float),
        np.asarray(ok,bool),np.asarray(frame,float),np.asarray(primary,float),np.asarray(aux,float))
    if (d.ndim!=2 or d.shape[1]!=5 or (ok.sum(1)<3).any() or
            np.any(ok&(~np.isfinite(d)|~np.isfinite(v)|(v<8.)|~np.isfinite(e)|
                       ~np.isfinite(p)|np.isinf(w)))):
        raise ValueError('invalid history')
    tag=ok&np.isfinite(w)
    n=tag.sum(1)
    low=np.where(ok,d+v*(e+np.where(tag,w,p)-.07),np.nan)
    high=np.where(ok,d+v*(e+np.where(tag,w,p)+.07+(~tag)),np.nan)
    select=np.where((n>=2)[:,None],tag,ok)
    lo=np.where(n==2,np.min(np.where(tag,low,np.inf),axis=1),median(low,select))
    hi=np.where(n==2,np.max(np.where(tag,high,-np.inf),axis=1),median(high,select))
    base=classify(lo,hi)
    gate=np.where(tag[:,-1],base,MISSING)
    current=classify(low[:,-1],high[:,-1])
    previous=classify(low[:,-2],high[:,-2])
    def corroborate(vote):
        return np.where(current==MISSING,MISSING,np.where(vote,current,UNCERTAIN))
    confirm=corroborate(current==base)
    adjacent=np.where(previous==MISSING,MISSING,corroborate(current==previous))
    either=corroborate((current==previous)|(current==base))
    return lo,hi,low,high,np.column_stack([base,gate,current,confirm,adjacent,either])


def metrics(data,truth):
    """Paired changes measured on the same set of eligible histories."""
    x=np.asarray(data)
    if (x.ndim!=2 or x.shape[1]!=len(METHODS) or not len(x)
            or not np.isin(x,list(CODES)).all() or truth not in (-1,0,1)):
        raise ValueError('bad states or truth')
    right=x==truth
    wrong=(x<=1)&~right
    for j,name in enumerate(METHODS):
        def count(a):
            return int(a.sum())
        yield dict(method=name,eligible=len(x),
             **{label:count(x[:,j]==value) for value,label in CODES.items()},
             correct=count(right[:,j]),wrong=count(wrong[:,j]),
             add_correct=count(right[:,j]&~right[:,0]),lose_correct=count(~right[:,j]&right[:,0]),
             add_wrong=count(wrong[:,j]&~wrong[:,0]),lose_wrong=count(~wrong[:,j]&wrong[:,0]))
