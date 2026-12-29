"""Causal access to recorded stereo states under a packet processing deadline."""
from dataclasses import dataclass

import numpy as np

from .pixel_clock import GRID,RECEIPTS,coordinates,interpolate,samples

# Additional wait after the simulated receipt, allowed forward projection, seconds.
MODES={'instant':(0.,0.),'wait50':(.05,0.),'wait100':(.1,0.),
       'project':(0.,.2),'wait50_project':(.05,.2)}
DELIVERY=(50,100,150,250,500)
CODES=('used','lost','no_age','outside','no_fit','not_ready','predicted','too_old')


@dataclass(frozen=True)
class Available:
    value: np.ndarray
    code: np.ndarray
    slot: np.ndarray
    required_s: np.ndarray


def match(state,finish,age,kept,transport_ms,mode,*,phase_ms=0):
    """A forecast may use the last completed state, never a late interpolation endpoint.

    The absolute query time is fixed. Transport changes only the packet
    release time relative to the independently recorded camera pipeline.
    An optional sub-tick phase shifts both the query and the release.
    """
    if (state.shape!=(len(GRID),6) or finish.shape!=GRID.shape or np.isinf(finish).any()
            or np.isinf(state).any() or np.any(np.isfinite(state).all(1)&~np.isfinite(finish))
            or np.any(np.isfinite(state).any(1)!=np.isfinite(state).all(1))
            or np.any(finish<GRID-1.e-9) or age.ndim!=2 or age.shape[1]!=len(RECEIPTS)
            or age.shape!=kept.shape or kept.dtype.kind!='b' or np.isinf(age).any()
            or transport_ms not in DELIVERY or not 0 <= phase_ms < 100):
        raise ValueError('invalid timing data')
    known=np.flatnonzero(np.isfinite(finish))
    if (np.diff(finish[known])<0.).any():
        raise ValueError('out-of-order stereo results')
    wait,span=MODES[mode]
    deadline=RECEIPTS-.5+(transport_ms+phase_ms)/1000.+wait
    t=RECEIPTS-(age-phase_ms/1000.)
    inside,i,j,f=samples(t)
    required=np.maximum(finish[i],finish[j])
    ready=required<=deadline
    # An omitted exposure is known only when its scheduled time is reached.
    # Treat its absence as a failed tick then, never as a reason to bypass
    # the latest available fit and look further into the past.
    failed=(~np.isfinite(finish[i])&(GRID[i]<=deadline))|(~np.isfinite(finish[j])&(GRID[j]<=deadline))
    x=interpolate(state,i,j,f)
    code=np.select([~kept,np.isnan(age),~inside,failed,~ready,~np.isfinite(x).all(2)],
                   [1,2,3,4,5,4],default=0).astype('u1')
    last=np.where(code==0,j,-1)
    if span>0. and len(known):
        waiting=(code==5)
        completed=np.minimum(np.searchsorted(finish[known],deadline,side='right'),
                             np.searchsorted(known,i,side='right'))-1
        last_done=np.where(completed>=0,known[np.maximum(completed,0)],-1)
        missing=np.flatnonzero(~np.isfinite(finish))
        if len(missing):
            absent=np.minimum(np.searchsorted(GRID[missing],deadline,side='right'),
                              np.searchsorted(missing,i,side='right'))-1
            last_done=np.maximum(last_done,np.where(absent>=0,missing[np.maximum(absent,0)],-1))
        bound=last_done
        k=np.maximum(bound,0)
        gap=t-GRID[k]
        fresh=(bound>=0)&(gap>=-1.e-9)&(gap<=span+1.e-9)
        available=np.isfinite(state[k]).all(-1)
        code[waiting&~fresh]=7
        code[waiting&fresh&~available]=4
        predict=waiting&fresh&available
        code[predict]=6
        last[predict]=k[predict]
        x[predict]=state[k[predict]]
        x[predict,:3]+=gap[predict,None]*x[predict,3:]
    used=(code==0)|(code==6)
    if np.any(used&((last<0)|(finish[last]>deadline))):
        raise ValueError('future observation used')
    x[~used]=np.nan
    return Available(coordinates(x),code,last,np.where(kept&inside,required,np.nan))
