"""Late-window tests for two independent report times and one bad reading."""
import numpy as np

from .timing_hints import median

FAULTS=('sparse','outage','one_early','one_late','shared')
RULES=('reserve','prefer3','mean2','agree2','single','omit_one')


def readings(age,delay,noise,prob,used,condition):
    """Simulate what the auxiliary age reader returns, in seconds."""
    if condition not in FAULTS:
        raise ValueError('unknown fault')
    present=(prob>=.4)&used
    if condition=='outage':
        present=used&(np.arange(5)<2)
    w=age+noise*.05
    if condition!='shared':
        w=w+delay
    if condition in ('one_early','one_late'):
        first=present&(np.cumsum(present,axis=-1)==1)
        w=w+first*(.5 if condition=='one_early' else -.5)
    return np.where(present,w,np.nan)


def estimate(residual,speed,used,frame,primary,aux):
    """Use timing metadata only for selection. Require optical support upstream."""
    d,v,ok,e,p,w=np.broadcast_arrays(np.asarray(residual,float),np.asarray(speed,float),
       np.asarray(used,bool),np.asarray(frame,float),np.asarray(primary,float),np.asarray(aux,float))
    if (d.ndim!=2 or d.shape[1]!=5 or (ok.sum(1)<3).any() or
            np.any(ok&(~np.isfinite(d)|~np.isfinite(v)|(v<8.)|~np.isfinite(e)|
                       ~np.isfinite(p)|np.isinf(w)))):
        raise ValueError('invalid late window')
    tagged=np.isfinite(w)&ok
    n=tagged.sum(1)
    a=d+v*(e+np.where(tagged,w,p)-.07)
    b=d+v*(e+np.where(tagged,w,p)+.07+(~tagged))
    reserve=np.stack([median(a,ok),median(b,ok)],axis=1)
    direct=np.stack([median(a,tagged),median(b,tagged)],axis=1)
    def prefer(k):
        return np.where((n>=k)[:,None],direct,reserve)
    # Exactly two tags must both support the direction. Above two, use the median.
    both=prefer(3)
    hull=np.stack([np.min(np.where(tagged,a,np.inf),axis=1),
                   np.max(np.where(tagged,b,-np.inf),axis=1)],axis=1)
    both[n==2]=hull[n==2]
    # Evaluate all single deletions of the tagged subset, leaving at least two.
    # With fewer than three tags, allow each tagged reading in turn to be bad
    # and replace it by the entire primary-based reserve interval.
    omit=reserve.copy()
    left=[]
    right=[]
    for j in range(5):
        rest=tagged&(np.arange(5)!=j)
        mask=np.where((n>=3)[:,None],rest,ok)
        low=np.where(rest,a,d+v*(e+p-.07))
        high=np.where(rest,b,d+v*(e+p+1.07))
        left.append(np.where(tagged[:,j],median(low,mask),np.inf))
        right.append(np.where(tagged[:,j],median(high,mask),-np.inf))
    omit[:,0]=np.minimum(prefer(3)[:,0],np.min(left,axis=0))
    omit[:,1]=np.maximum(prefer(3)[:,1],np.max(right,axis=0))
    answers=dict(reserve=reserve,prefer3=prefer(3),mean2=prefer(2),
                 agree2=both,single=prefer(1),omit_one=omit)
    if any(not np.isfinite(x).all() or (x[:,0]>x[:,1]).any() for x in answers.values()):
        raise ValueError('invalid estimate')
    return n,answers
