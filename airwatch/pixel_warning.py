"""Test the stereo warning on frozen image bearings with a controlled delay in eye B."""
import numpy as np

from .grid_fit import fit_slots
from .sync_warning import evidence, residual
from .turn_sync import Correction, points

TICKS=np.arange(180,436,3)
ONSET=240
DELAYS=(0,1,2,3)
POINTS=('anchor','center','offset')
LEVELS=('nominal','centered','robust')
RULES=('short4','long4')
CODES=('ok','before_lock','missing','geometry','sparse','rejected')
CAL=Correction(0,'nominal',0.,0.)


def lag(v,delay):
    """Sample an earlier stored direction without wrapping or filling lost matches."""
    if delay not in DELAYS or v.ndim!=2 or v.shape[1]!=3 or len(v)<=ONSET:
        raise ValueError('wrong replay grid')
    out=v.copy()
    out[ONSET:]=v[ONSET-delay:len(v)-delay]
    return out


def reference(angle,first,nominal):
    """Build calibration from the prefix only, before any monitored query."""
    if not 0.<nominal<np.inf:
        raise ValueError('invalid scale')
    earlier=angle[first:TICKS[0]] if first is not None else np.empty(0)
    used=earlier[np.isfinite(earlier)]
    result={'nominal':(0.,nominal),'centered':None,'robust':None}
    if len(used)>=60:
        center=float(np.median(used))
        width=float(np.median(np.abs(used-center)))*1.4826
        result.update(centered=(center,nominal),robust=(center,max(nominal,width)))
    return len(used),result


def analyze(eyes,u,v,first,nominal):
    angle=residual(eyes,u,v,CAL)
    n,settings=reference(angle,first,nominal)
    angle=angle.copy()
    angle[:first if first is not None else len(angle)]=np.nan
    tests={}
    for mode,ref in settings.items():
        for rule in RULES:
            if ref is None:
                tests[mode,rule]=None
            else:
                center,scale=ref
                tests[mode,rule]=evidence(angle-center,TICKS,scale,rule)
    xyz,code=points(eyes,u,v,CAL)
    available=np.flatnonzero(code==0)
    states=np.full((len(TICKS),2,3),np.nan)
    status=np.zeros(len(TICKS),'u1')
    for j,k in enumerate(TICKS):
        if first is None or k<first:
            status[j]=1
        elif code[k]:
            status[j]=int(code[k])+1
        else:
            keep=available[(available>=k-60)&(available<=k)]
            if len(keep)<24 or keep[0]>k-30:
                status[j]=4
            else:
                fit=fit_slots(keep,xyz[keep],k)
                if fit is None:
                    status[j]=5
                else:
                    states[j]=fit
    return angle,n,settings,tests,states,status
