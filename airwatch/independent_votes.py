"""Use untagged packets only for coverage. All decisive votes need independent time."""
import numpy as np

from .distinct_reports import confirm
from .rolling_evidence import CHANGE, N, WINDOW
from .screen_vote import SHIFTS
from .transition_clock import MISSING,classify

# Threshold padding in metres, corroborating votes, opportunities.
RULES={'pair3':(0.,2,3),'pair4':(0.,2,4),'triple4':(0.,3,4),
       'pad2':(2.,2,3),'pad5':(5.,2,3),'pad2_pair4':(2.,2,4)}


def apply(tagged,present,method):
    """Only a tagged, current measurement can be counted or confirmed.

    present is a mask of optical and packet availability, independent of the
    untagged report coordinates. No stale residual enters a decision.
    """
    b=np.asarray(tagged,float)
    if (b.ndim!=3 or b.shape[1:]!=(N,2) or present.shape!=b.shape[:2]
            or present.dtype.kind!='b' or (np.isfinite(b[...,0])&~present).any()):
        raise ValueError('different observations')
    margin,required,span=RULES[method]
    usable=np.lib.stride_tricks.sliding_window_view(present,WINDOW,axis=1).sum(-1)>=3
    shift=np.asarray(SHIFTS)[:,None,None]*(np.arange(N)>=CHANGE)
    raw=classify(b[...,0]-margin+shift,b[...,1]+margin+shift)
    inputs=np.where(usable,raw[...,WINDOW-1:],MISSING).astype('i1')
    out=confirm(inputs.reshape(-1,inputs.shape[-1]),required,span)[0].reshape(inputs.shape)
    return np.stack((inputs,out),axis=1)
