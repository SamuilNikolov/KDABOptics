"""Transfer an offset from separate calibration tracks. Never fit on the target."""
from dataclasses import dataclass

import numpy as np

from .lag_motion import GRID,TICKS,TRAIN

# Fitting policy, contaminated donor group(s), timing transfer error in ms.
POLICIES={'median':('median',None,0),'mean':('mean',None,0),
          'all_changed':('median','all',0),
          **{'one_'+str(i):('median',i,0) for i in range(4)},
          **{'clock_'+str(n):('median',None,n) for n in (-250,-100,100,250)}}
STATUS=('usable','few_donors','outside_grid','no_target')


@dataclass(frozen=True)
class Calibration:
    donor_ids: tuple
    group_ticks: np.ndarray
    ticks: np.ndarray
    status: np.ndarray


def pool(target,groups,clean,changed,policy):
    """Input choices are grid indices with -1 for missing. Each donor has one vote."""
    statistic,contam,bias=POLICIES[policy]
    donors=tuple(sorted(k for k in groups if k!=target))
    ids=[i for g in groups.values() for i in g]
    if (len(donors)!=4 or target not in groups or len(ids)!=len(set(ids))
            or any(len(y)!=2 for y in groups.values())):
        raise ValueError('need two disjoint tracks for each of five aircraft')
    estimates=[]
    for j,k in enumerate(donors):
        take=changed if contam in ('all',j) else clean
        values=np.stack([take[i] for i in groups[k]])
        if (values.ndim!=2 or values.dtype.kind!='i' or
                (values< -1).any() or (values>=len(TICKS)).any()):
            raise ValueError('invalid choices')
        # One or two passages per donor. Average the two central values when both exist.
        total=(values>=0).sum(0)
        in_ticks=np.where(values>=0,TICKS[values],0.)
        estimates.append(np.where(total,in_ticks.sum(0)/np.maximum(1,total),np.nan))
    group=np.stack(estimates)
    few=np.isfinite(group).sum(0)<3
    center=np.full(group.shape[1],np.nan)
    usable=group[:,~few]
    reducer=np.nanmedian if statistic=='median' else np.nanmean
    if usable.size:
        center[~few]=reducer(usable,axis=0)+bias/100.
    status=np.select([few,(center<TICKS[0])|(center>TICKS[-1])],[1,2],default=0).astype('u1')
    return Calibration(tuple(tuple(groups[k]) for k in donors),group,center,status)


def estimate(states,radio,mask,calibration):
    """Linearly interpolate the common 10 Hz optical grid at fractional donor offsets."""
    n=len(states)
    if (states.shape!=(n,161,2) or radio.shape!=(n,4,2) or mask.shape!=(n,4)
            or mask.dtype.kind!='b' or calibration.ticks.shape!=(n,)
            or not np.isfinite(radio[mask]).all()):
        raise ValueError('different held-out observations')
    status=calibration.status.copy()
    status[(status==0)&~mask.any(1)]=3
    tick=np.where(status==0,calibration.ticks,0.)-TICKS[0]
    lo=np.floor(tick).astype(int)
    hi=np.ceil(tick).astype(int)
    f=(tick-lo)[:,None,None]
    def at(index):
        return states[np.arange(n)[:,None],GRID[TRAIN:,index].T]
    predicted=(1.-f)*at(lo)+f*at(hi)
    residual=np.where(mask[...,None],radio-predicted,0.)
    vector=residual.sum(1)/np.maximum(1,mask.sum(1)[:,None])
    vector[status!=0]=np.nan
    if not np.isfinite(vector[status==0]).all():
        raise ValueError('incomplete optical grid')
    return vector,status
