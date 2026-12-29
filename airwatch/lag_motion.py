"""Blindly estimate a common time offset from horizontal optical and 1 Hz motion."""
from dataclasses import dataclass

import numpy as np

# 10 Hz optical grid from -8 to +8 s. Last four radio epochs are reserved for scoring.
RECEIPTS=np.arange(20,140,10)
TRAIN=8
TICKS=np.arange(-10,16)
GRID=RECEIPTS[:,None]-TICKS
ZERO=int(np.where(TICKS==0)[0][0])
METHODS=('centered','velocity','joint')
STATUS=('usable','few_calibration','short_span','weak_motion','no_holdout')
SCATTER=3.
SIGMA_M=3.
SIGMA_V=1.


@dataclass(frozen=True)
class Timing:
    eligible: np.ndarray
    status: np.ndarray
    spread: np.ndarray
    choice: np.ndarray
    score: np.ndarray


def align(optical,calibration,kept):
    """Estimate using only the first eight reports. Positive lag means older positions.

    The same set of report epochs supports every offset candidate. Absolute
    horizontal translation cancels out of the centered position loss.
    """
    if (optical.ndim!=4 or optical.shape[1:]!=(161,2,2) or
            calibration.shape!=(len(optical),TRAIN,2,2) or kept.shape!=(len(optical),TRAIN)
            or kept.dtype.kind!='b' or np.isinf(optical).any()
            or not np.isfinite(calibration[kept]).all()):
        raise ValueError('invalid optical or calibration grid')
    group=optical[:,GRID[:TRAIN]]
    mask=kept&np.isfinite(group).all((2,3,4))
    n=mask.sum(1)
    span=np.where(mask,np.arange(TRAIN),-1).max(1)-np.where(mask,np.arange(TRAIN),TRAIN).min(1)
    weight=mask/np.maximum(1,n[:,None])
    v=np.where(mask[...,None],group[:,:,ZERO,1],0.)
    avg=(v*weight[...,None]).sum(1,keepdims=True)
    spread=np.sqrt((np.square(v-avg).sum(-1)*weight).sum(1))
    spread[n==0]=np.nan
    status=np.select([n<4,span<4,spread<SCATTER],[1,2,3],default=0).astype('u1')
    delta=np.where(mask[:,:,None,None,None],calibration[:,:,None]-group,0.)
    dp=delta[:,:,:,0]
    dv=delta[:,:,:,1]
    centered=dp-(dp*weight[:,:,None,None]).sum(1,keepdims=True)
    pos=(np.square(centered).sum(-1)*weight[...,None]).sum(1)
    vel=(np.square(dv).sum(-1)*weight[...,None]).sum(1)
    scores=np.stack((pos,vel,pos/SIGMA_M**2+vel/SIGMA_V**2),axis=1)
    choice=scores.argmin(-1)
    choice[status!=0]=-1
    scores[status!=0]=np.nan
    return Timing(mask,status,spread,choice,scores)


def evaluate(optical,holdout,kept,timing,oracle_tick):
    """Evaluate all methods plus zero-lag and oracle references on the same future reports."""
    n=len(optical)
    if (oracle_tick not in TICKS or holdout.shape!=(n,len(RECEIPTS)-TRAIN,2,2)
            or kept.shape!=holdout.shape[:2] or kept.dtype.kind!='b'
            or not np.isfinite(holdout[kept]).all() or timing.choice.shape!=(n,len(METHODS))):
        raise ValueError('invalid withheld reports')
    estimates=optical[:,GRID[TRAIN:]]
    mask=kept&np.isfinite(estimates).all((2,3,4))
    total=mask.sum(1)
    eligible=timing.status.copy()
    eligible[(eligible==0)&(total==0)]=STATUS.index('no_holdout')
    choice=np.column_stack((np.full(n,ZERO),timing.choice,np.full(n,oracle_tick-TICKS[0])))
    residual=holdout[:,:,None,0]-estimates[:,:,:,0]
    avg=np.where(mask[...,None,None],residual,0.).sum(1)/np.maximum(1,total[:,None,None])
    vectors=avg[np.arange(n)[:,None],choice]
    vectors[(choice<0)|(total[:,None]==0)]=np.nan
    return mask,eligible,vectors
