"""Bounds with one unknown change in unreported age during a completed five-packet window."""
from dataclasses import replace
import numpy as np
from .source_window import infer
from .timing_hints import median

RULES=('tagged','reserve','one','split','prefer_tags','prefer_split')


def split(delta,speed,used,frame,primary,witness,radius,base):
    """Envelope of four possible break locations, including no change.

    Inputs follow source_window.infer. An unobserved segment may take any
    additional age in [0, 1] seconds, regardless of the previous segment.
    """
    seen=used&np.isfinite(witness)
    minimum=np.where(seen,witness-primary-(radius+.05),0.)
    maximum=np.where(seen,witness-primary+(radius+.05),1.)
    lo=np.full(len(used),np.inf)
    hi=np.full(len(used),-np.inf)
    count=np.zeros(len(used),dtype=np.uint8)
    for cut in range(1,5):
        low=np.empty_like(primary,float)
        high=np.empty_like(primary,float)
        for piece in (slice(0,cut),slice(cut,5)):
            low[:,piece]=np.maximum(0.,minimum[:,piece].max(1,keepdims=True))
            high[:,piece]=np.minimum(1.,maximum[:,piece].min(1,keepdims=True))
        valid=(low<=high+1.e-12).all(-1)
        count+=valid
        # Treat known source tags directly. For gaps, propagate only within
        # this candidate segment. Reject no split on the basis of position.
        a=frame-.02+np.where(seen,witness-radius,primary-.05+low)
        b=frame+.02+np.where(seen,witness+radius,primary+.05+np.maximum(low,high))
        left=median(delta+speed*a,used)
        right=median(delta+speed*b,used)
        lo=np.where(valid,np.minimum(lo,left),lo)
        hi=np.where(valid,np.maximum(hi,right),hi)
    ok=count>0
    if np.any(ok&((lo<base.lower_m-1.e-7)|(hi>base.upper_m+1.e-7)|(lo>hi))):
        raise ValueError('split expanded conservative bound')
    return replace(base,lower_m=np.where(ok,lo,np.nan),upper_m=np.where(ok,hi,np.nan),
                   status=np.where(ok,0,2)),count


def choose(direct,other):
    """Choose by available timestamps alone before examining the discrepancy."""
    use=direct.tagged>=3
    return replace(other,lower_m=np.where(use,direct.lower_m,other.lower_m),
                   upper_m=np.where(use,direct.upper_m,other.upper_m),
                   status=np.where(use,direct.status,other.status))


def methods(delta,speed,used,frame,primary,witness,radius):
    args=(delta,speed,used,frame,primary,witness,radius)
    data={k:infer(*args,k) for k in ('tagged','reserve','one')}
    data['split'],count=split(*args,data['reserve'])
    data['prefer_tags']=choose(data['tagged'],data['reserve'])
    data['prefer_split']=choose(data['tagged'],data['split'])
    return data,count
