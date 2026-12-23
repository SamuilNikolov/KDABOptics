"""Position versus integrated reported velocity. This check has no camera or identity evidence."""
from collections import deque

import numpy as np

# Numbers of intervals at 5 Hz, then discrepancy thresholds in metres per second.
LIMITS = {20:4.,35:2.5}
METHODS = ('endpoints','linear','correlated')


def matrix(t):
    """Trapezoidal integration through each timestamp, including an initial zero."""
    t = np.asarray(t,float)
    dt = np.diff(t)
    if (t.ndim!=1 or not 2<=len(t)<=max(LIMITS)+1 or not np.isfinite(t).all()
            or np.any((dt<.0999999)|(dt>.3000001))):
        raise ValueError('expected a contiguous 5 Hz series')
    step = np.diag(dt*.5,-1)
    step[1:,1:] += np.diag(dt*.5)
    return np.cumsum(step,axis=0)


def contrasts(t):
    """Endpoint and fitted slopes with intercepts. The covariance model is experimental."""
    t = np.asarray(t,float)
    integ = matrix(t)
    x = t-t[0]
    design = np.column_stack((np.ones(len(t)),x))
    cov = 9.*.9**(abs(x[:,None]-x)/.2) + .25**2*(integ@integ.T)
    a = np.linalg.solve(cov,design)
    end = np.zeros(len(t))
    end[0],end[-1] = -1./x[-1],1./x[-1]
    centered = x-x.mean()
    return integ,dict(endpoints=end,linear=centered/(centered@centered),
                      correlated=np.linalg.solve(a.T@design,a.T)[1])


def measure(t,positions,velocities):
    """Compare integrated velocity minus reported displacement in local ENU."""
    integ,weights = contrasts(t)
    p,v = (np.asarray(a,float) for a in (positions,velocities))
    if p.shape!=v.shape or p.shape!=(len(t),3) or not np.isfinite([p,v]).all():
        raise ValueError('expected finite ENU measurements')
    y = integ@v-(p-p[0])
    return {k:w@y for k,w in weights.items()}


class History:
    """One feed ID. Missing or misaligned telemetry interrupts all report-only windows."""
    def __init__(self):
        self.samples = deque(maxlen=max(LIMITS)+1)
        self.last = -np.inf

    def push(self,t,point,velocity):
        if not self.last<t<np.inf:
            raise ValueError('expected increasing packet times')
        dt = t-self.last
        self.last = t
        if not .0999999<=dt<=.3000001 or point is None or velocity is None:
            self.samples.clear()
        if point is None or velocity is None:
            return {}
        p,v = (np.array(x,float) for x in (point,velocity))
        if p.shape!=(3,) or v.shape!=(3,) or not np.isfinite([p,v]).all():
            raise ValueError('invalid reports')
        self.samples.append((t,p,v))
        out = {}
        for n in LIMITS:
            if len(self.samples)>n:
                out[n] = measure(*zip(*list(self.samples)[-n-1:]))
        return out
