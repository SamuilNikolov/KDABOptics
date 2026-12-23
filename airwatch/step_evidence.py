"""Short-window change estimates for a single downstream position report stream.

Fit a common local motion polynomial plus an abrupt ENU translation. A report
discontinuity is evidence about the report sequence only. A synchronized visual
history separately measures the change in transverse disagreement. No truth,
onset, aircraft ID metadata or feed-dependent localization is used.
"""
from collections import deque
from dataclasses import dataclass
import math

import numpy as np

from .displacement import project


@dataclass(frozen=True)
class Sample:
    t: float
    point: np.ndarray
    observation: dict | None = None


def contrast(stamps,split,sigma_m=3.,rho=.9,order=2):
    """GLS weights for the step coefficient, after fitting nuisance motion.

    For each component y, the estimate is w @ y. The weights cancel smooth
    position, velocity and optionally acceleration terms. Time is centered
    separately in every window, so uneven report intervals are allowed.
    """
    stamps = np.asarray(stamps,float)
    n = len(stamps)
    if (stamps.ndim!=1 or order not in (1,2) or not 3<=split<=n-3
            or not np.isfinite(stamps).all() or np.any(np.diff(stamps)<=0)):
        raise ValueError('invalid times or split')
    if not math.isfinite(sigma_m) or sigma_m<=0 or not 0<=rho<1:
        raise ValueError('invalid noise model')
    u = (stamps-stamps[split])/(stamps[-1]-stamps[0])
    design = np.column_stack([np.vander(u,order+1,increasing=True),np.arange(n)>=split])
    delta = abs(stamps[:,None]-stamps[None,:])
    noise = sigma_m**2*(rho**(delta/.2))
    # Finite independent noise floor avoids a singular covariance for rounded positions.
    noise.flat[::n+1] += .25**2
    L = np.linalg.cholesky(noise)
    white = np.linalg.solve(L,design)
    inverse = np.linalg.solve(white.T@white,white.T)
    weights = np.linalg.solve(L.T,inverse[-1])
    sigma = float(np.linalg.norm(inverse[-1]))
    return weights,sigma,L,white,inverse


def visual(samples,weights,split,delta,sigma):
    """Project each packet on its own observed optical plane before differencing."""
    obs = [s.observation for s in samples]
    if any(o is None for o in obs):
        return dict(status='missing_optics')
    if len({o['track'] for o in obs})!=1:
        return dict(status='track_change')
    terms = [project(o,s.point) for s,o in zip(samples,obs,strict=True)]
    if any(v is None for v in terms):
        return dict(status='outside_geometry')
    basis,values,ranges = zip(*terms)
    measured = weights@np.asarray(values)
    along = float(np.dot(delta,obs[split]['ray_enu']))
    predicted = basis[split]@delta
    scale = math.hypot(sigma,np.linalg.norm(weights*np.asarray(ranges))*math.radians(.02))
    transverse = float(np.linalg.norm(measured))
    out = dict(status='available',right_m=float(measured[0]),up_m=float(measured[1]),
               magnitude_m=transverse,score=transverse/scale,report_along_ray_m=along,
               projected_report_m=float(np.linalg.norm(predicted)),
               vector_difference_m=float(np.linalg.norm(measured-predicted)))
    # A wingspan estimate is often badly biased. Require one consistent visual
    # class and a complete unassisted span history before computing its change.
    if (any(not o.get('visual_model') or (o.get('metric') or {}).get('method')!='frontal_span'
            for o in obs) or len({o['visual_model'] for o in obs})!=1):
        return out
    distances = np.array([o['metric']['range_m'] for o in obs],float)
    if not np.isfinite(distances).all() or np.any(distances<=0):
        raise ValueError('invalid optical range')
    out['span_change_m'] = float(weights@(np.asarray(ranges)-distances))
    return out


def estimate(samples,split,sigma_m=3.,rho=.9,order=2):
    stamps = [s.t for s in samples]
    weights,sigma,L,white,inverse = contrast(stamps,split,sigma_m,rho,order)
    points = np.stack([s.point for s in samples])
    if points.shape!=(len(stamps),3) or not np.isfinite(points).all():
        raise ValueError('invalid position')
    positions = points-points[0]
    whitened = np.linalg.solve(L,positions)
    coefficients = inverse@whitened
    residual = whitened-white@coefficients
    scatter = float(np.linalg.norm(residual)/math.sqrt(3*(len(samples)-white.shape[1])))
    delta = weights@positions
    magnitude = float(np.linalg.norm(delta))
    score = magnitude/(sigma*max(1.,scatter))
    # Test whether a bounded timestamp step alone could explain the report jump.
    # The fitted local velocity comes from the reports, never from a visual label.
    velocity = coefficients[1]/(stamps[-1]-stamps[0])
    speed2 = float(velocity@velocity)
    lag = float(delta@velocity/speed2) if speed2>1.e-6 else 0.
    unexplained = float(np.linalg.norm(delta-velocity*min(.25,max(-.25,lag))))
    guarded = unexplained/(sigma*max(1.,scatter))
    result = visual(samples,weights,split,delta,sigma)
    supported = (result['status']=='available' and result['score']>=4.
                 and result['vector_difference_m']<=max(3.*sigma,.35*magnitude))
    return dict(onset_s=stamps[split],available_s=stamps[-1],enu_m=delta.tolist(),
                magnitude_m=magnitude,noise_m=sigma,scatter=scatter,score=score,
                report_jump=score>=5.,visual=result,transverse_supported=bool(score>=5. and supported),
                implied_time_s=lag if speed2>1.e-6 else None,min_step_m=unexplained,
                time_score=guarded,time_guarded=guarded>=5.)


class StepHistory:
    """Advance once per distinct position packet. Never extrapolate through a gap."""
    def __init__(self,hz=5,sigma_m=3.,rho=.9,order=2):
        if hz not in (1,2,5,10) or order not in (1,2):
            raise ValueError('unsupported cadence or polynomial order')
        if not math.isfinite(sigma_m) or sigma_m<=0 or not 0<=rho<1:
            raise ValueError('invalid noise model')
        self.before = max(4,round(1.2*hz))
        self.after = max(3,round(.6*hz))
        self.history = deque(maxlen=self.before+self.after)
        self.max_gap = 1.5/hz
        self.params = sigma_m,rho,order

    def step(self,t,point,observation=None):
        point = np.asarray(point,float)
        if (not math.isfinite(t) or point.shape!=(3,) or not np.isfinite(point).all()
                or self.history and t<=self.history[-1].t):
            raise ValueError('invalid or repeated packet')
        if self.history and t-self.history[-1].t>self.max_gap:
            self.history.clear()
        self.history.append(Sample(t,point.copy(),observation))
        if len(self.history)<self.history.maxlen:
            return None
        return estimate(self.history,self.before,*self.params)
