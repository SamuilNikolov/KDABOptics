"""Check for changes in the difference of two position clocks, on matched samples."""
from dataclasses import dataclass

import numpy as np

from .age_provenance import Tags
from .timing_hints import Evidence


@dataclass(frozen=True)
class Check:
    tested: np.ndarray
    conflict: np.ndarray

    def apply(self,result,*,require):
        """Veto a contradiction. Never shift a position to improve agreement."""
        if result.eligible.shape!=self.tested.shape:
            raise ValueError('incompatible cohorts')
        keep=result.eligible&(self.tested if require else True)
        valid=keep&~self.conflict
        return Evidence(np.where(valid,result.lower,np.nan),
                        np.where(valid,result.upper,np.nan),keep)


def check(times,delivered,primary: Tags,second: Tags):
    """Inputs must already be joined to the same position keys and clock domains.

    Compare across early and late windows only if both instruments retained
    their respective calibration generations. Clock numbers are local to
    each instrument. Common offsets on each instrument cancel independently.
    """
    t,ok,h,g,j,r,k,s=np.broadcast_arrays(
        np.asarray(times,float),np.asarray(delivered,bool),primary.age,primary.group,
        primary.jitter,second.age,second.group,second.jitter)
    if (t.ndim<1 or not 1<=t.shape[-1]<=32 or not np.isfinite(t).all()
            or (np.diff(t,axis=-1)<=0).any()):
        raise ValueError('invalid timing check window')
    for age,group,error in ((h,g,j),(r,k,s)):
        if (group.dtype.kind not in 'iu' or (group<0).any()
                or np.any((group>0)&(~np.isfinite(age)|~np.isfinite(error)|(error<0)))):
            raise ValueError('invalid matched tag')
    trusted=ok&(g>0)&(k>0)
    early=trusted&(t>=1.3)&(t<6.7)
    late=trusted&(t>=9.3)&(t<14.7)
    def same(v):
        return v[..., :,None]==v[...,None,:]
    pairs=early[..., :,None]&late[...,None,:]&same(g)&same(k)
    diff=h-r
    deviation=np.abs(diff[..., :,None]-diff[...,None,:])
    tolerance=(j+s)[..., :,None]+(j+s)[...,None,:]
    return Check(pairs.any(axis=(-2,-1)),(pairs&(deviation>tolerance+1.e-9)).any(axis=(-2,-1)))
