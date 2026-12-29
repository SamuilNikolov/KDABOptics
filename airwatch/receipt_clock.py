"""Join completed 10 Hz optical estimates to a receiver clock with bounded wait."""
from dataclasses import dataclass

import numpy as np

from .timing_hints import median

MAX_AGE=.2
BUDGETS={'now':0.,'wait50':.05,'wait100':.1}
CLOCKS=('primary','reserve','verified','shared','partial','prefer')
PROFILES={'nominal':(0,)*5,'hidden500':(500,)*5,'hidden1000':(1000,)*5,
          'step500':(0,0,500,500,500),'pulse':(0,1000,1000,0,0)}


@dataclass(frozen=True)
class Join:
    tick: np.ndarray
    observed_s: np.ndarray
    completion_s: np.ndarray


def asof(t,stamps,finished,offset,budget):
    """Use only timestamps and completed queries, even when the last one failed.

    t contains radio receipt epochs in receiver seconds. Missing images have
    NaN finish times. A known camera clock offset is not assumed. Offset here is
    the simulated error in recorded frame timestamps relative to the receiver.
    """
    t=np.asarray(t,float)
    stamps=np.asarray(stamps,float)
    finish=np.asarray(finished,float)
    error=np.asarray(offset,float)
    if (t.ndim!=2 or error.shape!=(len(t),1) or stamps.ndim!=1 or not len(stamps)
            or finish.shape!=stamps.shape or budget not in BUDGETS
            or not np.isfinite(t).all() or not np.isfinite(error).all()
            or not np.isfinite(stamps).all() or np.isinf(finish).any()
            or (np.diff(stamps)<=0.).any() or (np.diff(t,axis=1)<=0.).any()
            or (finish<stamps).any()):
        raise ValueError('invalid timing data')
    ready=np.flatnonzero(np.isfinite(finish))
    if (np.diff(finish[ready])<0.).any():
        raise ValueError('unordered optical outputs')
    times=stamps[ready]
    n=np.searchsorted(finish[ready],t+BUDGETS[budget],side='right')
    m=np.searchsorted(times,t-error,side='right')
    last=np.minimum(n,m)-1
    tick=np.full(t.shape,-1,dtype=int)
    tick[last>=0]=ready[last[last>=0]]
    observed=stamps[tick]+error-t
    tick[observed < -MAX_AGE-1.e-9]=-1
    if ((tick>=0)&((observed>1.e-9)|(finish[tick]>t+BUDGETS[budget]))).any():
        raise ValueError('future observation')
    return Join(tick,np.where(tick>=0,observed,np.nan),np.where(tick>=0,finish[tick],np.nan))


def bounds(speed,residual,used,frame,primary,witness,clock):
    """Return median residual bounds in metres from one five-report late window.

    A missing auxiliary timestamp leaves 0–1 s of possible unobserved delay.
    The primary-only control ignores that possibility. Prefer uses only
    independently timed reports when three or more are present.
    """
    if clock not in CLOCKS:
        raise ValueError('unknown timestamp treatment')
    v,r,ok,e,p,w=np.broadcast_arrays(np.asarray(speed,float),np.asarray(residual,float),
           np.asarray(used,bool),np.asarray(frame,float),np.asarray(primary,float),np.asarray(witness,float))
    if (v.ndim!=2 or v.shape[-1]!=5 or np.any(ok&(~np.isfinite(v)|~np.isfinite(r)|
            ~np.isfinite(e)|~np.isfinite(p)|np.isinf(w)|(v<8.)))):
        raise ValueError('invalid observations')
    present=np.isfinite(w)&ok&(clock not in ('primary','reserve'))
    if clock=='prefer':
        ok=np.where(present.sum(-1,keepdims=True)>=3,present,ok)
    estimate=np.where(present,w,p)
    extra=np.where(present | (clock=='primary'),0.,1.)
    mask=ok&(ok.sum(-1,keepdims=True)>=3)
    return (median(r+v*(e+estimate-.07),mask),
            median(r+v*(e+estimate+.07+extra),mask),present.sum(-1),ok.sum(-1))
