"""Signed auxiliary clock faults for paired offline trials. All times are seconds."""
import numpy as np

from .rolling_evidence import CHANGE, N
from .screen_vote import project

CASES=(('none',0),('sustained',500),('sustained',1500),('bursty',500))
FAULTS=('clean','short100','long100','short250','long250','first_short500',
        'gap3','outage','share10','share50','shared')
METHODS=('pair3','triple4','pad2')


def changes(extra):
    """Return additional age errors, or NaN to withhold a tag. No effect before onset."""
    if (extra.ndim!=2 or extra.shape[1]!=N or not np.isfinite(extra).all()
            or np.any(extra<0) or np.any(extra[:,:CHANGE]!=0)):
        raise ValueError('unexpected extra-age timeline')
    after=np.arange(N)-CHANGE
    changes={'clean':np.zeros(extra.shape)}
    for ms in (100,250):
        for name,sign in [('short',-1),('long',1)]:
            changes[name+str(ms)]=np.broadcast_to((after>=0)*(sign*ms/1000.),extra.shape)
    for name,mask,value in [('first_short500',after==0,-.5),
                            ('gap3',(after>=0)&(after<3),np.nan),('outage',after>=0,np.nan)]:
        changes[name]=np.broadcast_to(np.where(mask,value,0.),extra.shape)
    changes.update(share10=-.1*extra,share50=-.5*extra,shared=-extra)
    return changes


def intervals(report,station,speed,frame,observed):
    """Only the supplied auxiliary readings may contribute a residual."""
    if observed.shape!=report.shape or np.isinf(observed).any():
        raise ValueError('invalid clock')
    tagged=np.isfinite(observed)
    bounds=project(report,station,speed,frame,np.zeros_like(observed),observed)
    bounds[~tagged]=np.nan
    return bounds
