"""Per-report position-age range when the shared fraction also has a lower bound."""
import numpy as np

from .age_envelope import CAMERA,CAP,NOISE
from .rolling_evidence import CHANGE,N

RANGES={'unknown':(0.,1.),'max50':(0.,.50),'known10':(.10,.10),
        'wide':(.40,.60),'narrow':(.45,.55),'known50':(.50,.50)}
CASES=(('sustained',500),('sustained',1500),('bursty',500),('ramp',500))


def fractions():
    """Fault schedules for simulation only. The estimator never sees these values."""
    d=np.arange(N)-CHANGE
    return dict(clean=np.zeros(N),share10=np.full(N,.1),share50=np.full(N,.5),
                shared=np.ones(N),release=np.where(d<3,.5,0.),join=np.where(d<3,0.,.5))


def limits(p,q,rule):
    """Return possible ages plus camera margin, or reject an infeasible pair."""
    if (p.ndim!=2 or p.shape!=q.shape or p.shape[1]!=N or not np.isfinite(p).all()
            or np.isinf(q).any()):
        raise ValueError('invalid observations')
    lower,upper=RANGES[rule]
    p0,p1=p-NOISE,p+NOISE
    q0,q1=q-NOISE,q+NOISE
    # q0 <= b+(1-r)h <= (1-lower)A + lower*p1, where A=b+h.
    lo=np.maximum(np.maximum(p0,q0),(q0-lower*p1)/(1.-lower))
    hi=np.minimum(p1+CAP,q1+upper*CAP)
    if upper<1.:
        hi=np.minimum(hi,(q1-upper*p0)/(1.-upper))
    conflict=(q1<p0-1.e-12)|(lo>hi+1.e-12)
    return np.where(conflict,np.nan,lo-CAMERA),np.where(conflict,np.nan,np.maximum(lo,hi)+CAMERA),conflict
