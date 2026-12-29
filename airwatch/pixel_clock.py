"""Transfer an independently estimated lag onto fixed and moving image-derived states."""
from dataclasses import dataclass

import numpy as np

DRAWS=96
RECEIPTS=np.arange(3.,15.)
GRID=np.arange(131)/10.+1.5
SEED=496901
EXTRA={'same':0.,'late100':.1,'late500':.5}
ARMS=('shared','raw','fallback','strict','known')
CODES=('used','lost','no_age','outside','no_fit','not_ready','predicted')
SHIFTS=(0,-25,25)
NOISE=(3.,3.,5.,1.)
CUT=20.


@dataclass(frozen=True)
class Signals:
    jitter: np.ndarray
    retained: np.ndarray
    reading_error: np.ndarray
    noise: np.ndarray


def noise(index):
    """Schedules and measurement errors are shared across all treatments of this passage."""
    rng=np.random.default_rng(SEED+index)
    shape=(DRAWS,len(RECEIPTS))
    jitter=rng.uniform(-.05,.05,shape)
    kept=rng.random(shape)>=.15
    reading=np.where(rng.random(shape)>=.4,rng.uniform(-.05,.05,shape),np.nan)
    error=rng.normal(size=(*shape,4))*NOISE
    rho=.9**5
    for i in range(1,len(RECEIPTS)):
        error[:,i,:3]=rho*error[:,i-1,:3]+np.sqrt(1.-rho*rho)*error[:,i,:3]
    return Signals(jitter,kept,reading,error)


def samples(t):
    """Interpolation endpoints in 10 Hz integer slots, including the last sample."""
    idx=(t-GRID[0])*10.
    idx=np.where(np.abs(idx-np.rint(idx))<1.e-10,np.rint(idx),idx)
    good=(idx>=0.)&(idx<len(GRID))&(idx<=len(GRID)-1)
    idx=np.where(good,idx,0.)
    lo=np.floor(idx).astype(int)
    hi=np.ceil(idx).astype(int)
    return good,lo,hi,(idx-lo)[...,None]


def interpolate(data,lo,hi,f):
    return (1.-f)*data[lo]+f*data[hi]


def coordinates(state):
    return np.concatenate((state[...,:3],np.linalg.norm(state[...,3:5],axis=-1,keepdims=True)),axis=-1)


def simulate(target,draws,extra):
    """Generate packet positions before a horizontal shift, speed and scoring direction."""
    t=RECEIPTS-.5-extra+draws.jitter
    ok,i,j,f=samples(t)
    if not ok.all() or target.shape!=(131,6) or not np.isfinite(target).all():
        raise ValueError('incomplete trajectory')
    truth=interpolate(target,i,j,f)
    values=coordinates(truth)
    if np.any(values[...,3]<8.):
        raise ValueError('unreliable horizontal course')
    return values+draws.noise,truth[...,3:5]/values[...,3:4]


def corrections(shared,reading):
    """Neither injected age nor target identity is used in the three estimated modes."""
    if (shared.shape!=(len(reading),) or reading.ndim!=2 or reading.shape[1]!=len(RECEIPTS)
            or np.isinf(reading).any() or np.isinf(shared).any()):
        raise ValueError('invalid clocks')
    age=np.broadcast_to(shared[:,None],reading.shape)
    return dict(shared=age,raw=np.zeros_like(age),fallback=age+np.nan_to_num(reading),
                strict=age+reading)


def optical(state,age,kept):
    if (state.shape!=(len(GRID),6) or age.ndim!=2 or age.shape[1]!=len(RECEIPTS)
            or kept.shape!=age.shape or kept.dtype.kind!='b' or np.isinf(age).any()
            or np.isinf(state).any() or (np.isnan(state).any(1)!=np.isnan(state).all(1)).any()):
        raise ValueError('incompatible optical series')
    ok,i,j,f=samples(RECEIPTS-age)
    x=interpolate(state,i,j,f)
    code=np.select([~kept,np.isnan(age),~ok,~np.isfinite(x).all(2)],[1,2,3,4],default=0).astype('u1')
    x[code!=0]=np.nan
    return coordinates(x),code


def windows(values,valid):
    """Average over each nonoverlapping four-report window, requiring two comparisons."""
    if values.shape[:2]!=valid.shape or valid.dtype.kind!='b' or valid.shape[1]!=12:
        raise ValueError('unmatched windows')
    n=valid.reshape(-1,3,4).sum(2)
    avg=np.where(valid[...,None],values,0.).reshape(len(values),3,4,-1).sum(2)/np.maximum(n[...,None],1)
    avg[n<2]=np.nan
    return avg.reshape(-1,values.shape[-1])


def evaluate(residual,direction):
    if residual.shape[1:]!=(4,) or direction.shape!=(len(residual),2):
        raise ValueError('expected horizontal, height and speed comparisons')
    used=np.isfinite(residual).all(1)
    if not np.array_equal(used,np.isfinite(direction).all(1)):
        raise ValueError('different scoring support')
    result={'available':used,'false':np.linalg.norm(residual[:,:2],axis=1)>=CUT}
    for name,shift in [('forward',25),('backward',-25)]:
        change=direction*shift
        v=residual[:,:2]+change
        warn=np.linalg.norm(v,axis=1)>=CUT
        reverse=(v*change).sum(1)<0.
        result[name]=warn&~reverse
        result[name+'_reverse']=warn&reverse
    return result
