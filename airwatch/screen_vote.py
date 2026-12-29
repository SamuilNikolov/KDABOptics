"""Apply an optical quality veto at the existing frame. Never search past a rejected fit."""
import numpy as np

from .distinct_reports import confirm
from .fit_consistency import RULES
from .path_fallback import vote
from .rolling_evidence import CHANGE,N

SCREENS={'original':('original',None),'scatter10':('scatter',10.),'scatter5':('scatter',5.),
         'forecast10':('forecast',10.),'recent5':('recent',5.),'combined10':('combined',10.)}
STATUS=('used','lost','no_recent_frame','no_fit','slow','short','inconsistent')
SHIFTS=(0,-15,15,-25,25,-40,40)


def screen(station,speed,indices,kept,masks,short,rule):
    """Classify every opportunity independently of the reported position or displacement."""
    if (station.ndim!=1 or not station.size or not station.shape==speed.shape==masks.shape==short.shape
            or indices.shape!=kept.shape or kept.dtype.kind!='b' or indices.dtype.kind!='i'
            or masks.dtype.kind not in 'iu' or short.dtype.kind not in 'iu'
            or np.any((indices< -1)|(indices>=len(station))) or (masks&short).any()
            or np.isinf(station).any() or np.isinf(speed).any() or
            not np.array_equal(np.isfinite(station),np.isfinite(speed))
            or not np.array_equal(np.isfinite(station),(masks&1)>0)):
        raise ValueError('mismatched estimates or frame indices')
    bit=1<<RULES.index(SCREENS[rule])
    idx=np.maximum(indices,0)
    pos=station[idx]
    v=speed[idx]
    status=np.select([~kept,indices<0,~np.isfinite(pos),v<8.,
                      (short[idx]&bit)>0,(masks[idx]&bit)==0],
                     list(range(1,len(STATUS))),default=0).astype('u1')
    return status,np.where(status==0,pos,np.nan),np.where(status==0,v,np.nan)


def project(report,station,speed,relative,primary,tag):
    """Use the established time uncertainty and the current optical velocity."""
    if (not report.shape==station.shape==speed.shape==relative.shape==primary.shape==tag.shape
            or report.ndim!=2 or report.shape[1]!=N or not np.isfinite(report).all()
            or not np.isfinite(primary).all() or np.isinf(tag).any()
            or np.any(np.isfinite(station)&(~np.isfinite(relative)|~np.isfinite(speed)|(speed<8.)))):
        raise ValueError('invalid projection inputs')
    age=np.where(np.isfinite(tag),tag,primary+.5)
    width=np.where(np.isfinite(tag),.07,.57)
    center=report-station+speed*(relative+age)
    return center[...,None]+(speed*width)[...,None]*np.array([-1.,1.])


def actions(bounds):
    """Return packet votes and confirmed directions for matched report perturbations."""
    later=np.arange(N)>=CHANGE
    decisions=[]
    for m in SHIFTS:
        current=vote(bounds,m*later)
        decisions.append(np.stack([current,confirm(current,2,3)[0]]))
    return np.stack(decisions)
