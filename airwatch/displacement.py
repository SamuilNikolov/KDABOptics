"""Measure reported minus optical displacement on a linked track. All inputs are causal."""
from collections import deque
import math

import numpy as np

from .compare import separation


def project(observation,point):
    """Rows of B span the plane perpendicular to the observed optical bearing."""
    origin = np.asarray(observation['eye_enu'],float)
    ray = np.asarray(observation['ray_enu'],float)
    delta = np.asarray(point,float)-origin
    if (ray.shape!=(3,) or delta.shape!=(3,) or not np.isfinite(delta).all()
            or abs(np.linalg.norm(ray)-1.)>1.e-6 or not np.isfinite(ray).all()):
        raise ValueError('invalid ray or position')
    ray = ray/np.linalg.norm(ray)
    right = np.array([ray[1],-ray[0],0.])
    norm = np.linalg.norm(right)
    if norm<1.e-6 or delta@ray<=0:
        return None
    right /= norm
    basis = np.stack((right,np.cross(right,ray)))
    return basis,basis@delta,float(np.linalg.norm(delta))


def solve(samples,report_sigma=0.,correlation=0.):
    """Fit a constant ENU report bias. Independent position noise, shared boresight sensitivity."""
    if len(samples)<12 or samples[-1][0]-samples[0][0]<3.:
        return None
    times,bases,residuals,variance,systematic = zip(*samples)
    b = np.asarray(bases)
    y = np.asarray(residuals).ravel()
    design = b.reshape(-1,3)
    w = np.repeat(1./np.asarray(variance),2)
    if correlation and report_sigma:
        # Correlated ENU errors projected onto a changing tangent plane.
        epochs = np.repeat(times,2)
        lag = np.abs(epochs[:,None]-epochs[None,:])/.2
        noise = report_sigma**2*(correlation**lag)*(design@design.T)
        noise.flat[::len(noise)+1] = 1./w
        L = np.linalg.cholesky(noise)
        transformed = np.linalg.solve(L,np.column_stack((design,y)))
        weighted,observed = transformed[:,:3],transformed[:,3]
    else:
        weighted,observed = design*np.sqrt(w[:,None]),y*np.sqrt(w)
    gram = weighted.T@weighted
    values = np.linalg.eigvalsh(gram)
    if values[0]<=1.e-10*values[-1]:
        return dict(status='unobservable')
    cov = np.linalg.inv(gram)
    mapping = cov@weighted.T
    x = mapping@observed
    e = observed-weighted@x
    # Treat constant alignment error as shared across all observations in the window.
    bias = np.vstack([np.eye(2)*v for v in systematic])
    sensitivity = mapping@(np.linalg.solve(L,bias) if correlation and report_sigma else bias*np.sqrt(w[:,None]))
    scale = max(1.,float(e@e)/(len(y)-3))
    total = cov*scale+sensitivity@sensitivity.T
    sigma = float(np.sqrt(np.linalg.eigvalsh(total)[-1]))
    status = 'weak_geometry' if sigma>50. else 'inconsistent' if scale>4. else 'conditional'
    return dict(status=status,enu_m=x.tolist(),horizontal_m=math.hypot(x[0],x[1]),
                vertical_m=float(x[2]),worst_sigma_m=sigma,component_sigma_m=np.sqrt(total.diagonal()).tolist(),
                normalized_scatter=scale,samples=len(times),duration_s=float(times[-1]-times[0]))


class Offset:
    """Single historical link. A scale estimate never enters the bearing calculation."""
    def __init__(self,report_sigma_m=3.,optical_sigma_deg=.02,alignment_sigma_deg=.015,
                 correlation=.9,clock_bound_s=.25,report_hz=5):
        if report_hz not in (1,2,5,10):
            raise ValueError('unsupported report rate')
        self.max_gap = max(.45,1.4/report_hz)
        self.window = max(2.,3.4/report_hz)
        self.minimum = 4 if report_hz<=2 else 6
        if not all(math.isfinite(v) and v>=0 for v in (report_sigma_m,optical_sigma_deg,alignment_sigma_deg)):
            raise ValueError('uncertainties must be finite and nonnegative')
        if not report_sigma_m and not optical_sigma_deg:
            raise ValueError('provide a nonzero random uncertainty')
        if not 0<=correlation<1:
            raise ValueError('invalid 200 ms report error correlation')
        self.rho = correlation
        if not 0<=clock_bound_s<=1.:
            raise ValueError('time bound must be in [0,1] seconds')
        self.bound = clock_bound_s
        self.sigma = report_sigma_m
        self.random = math.radians(optical_sigma_deg)
        self.fixed = math.radians(alignment_sigma_deg)
        self.samples = deque(maxlen=64)
        self.last = -math.inf
        self.single = self.accumulated = self.angular = self.adjusted = self.timed = 0

    def step(self,t,o,p,*,fit=True):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('expected a new report timestamp')
        projected = project(o,p)
        if t-self.last>self.max_gap or projected is None:
            self.samples.clear()
            self.single = self.accumulated = self.angular = self.adjusted = self.timed = 0
        self.last = t
        if projected is None:
            return dict(status='outside_geometry')
        basis,y,d = projected
        var = self.sigma**2+(d*self.random)**2
        fixed = d*self.fixed
        self.samples.append((t,basis,y,var,fixed))
        while t-self.samples[0][0]>6.+1.e-7:
            self.samples.popleft()
        angle = separation(o,p)
        z = float(np.linalg.norm(y)/math.sqrt(var+fixed**2))
        self.angular = self.angular+1 if angle>.16 else 0
        self.single = self.single+1 if z>3.5 else 0
        out = dict(status='measured',right_m=float(y[0]),up_m=float(y[1]),transverse_m=math.hypot(*y),
                   angle_deg=angle,score=z,angular=self.angular>=3,normalized=self.single>=3,
                   accumulated=False,correlation_adjusted=False,time_guarded=False,assessment='warming_up')
        recent = [s for s in self.samples if t-s[0]<=self.window+1.e-7]
        if len(recent)>=self.minimum and t-recent[0][0]>=.9:
            # A short vector sum retains direction. Do not count alignment bias as
            # independent noise on repeated frames.
            mean = np.mean([s[2] for s in recent],axis=0)
            spread = math.sqrt(sum(s[3] for s in recent)+sum(s[4] for s in recent)**2)/len(recent)
            score = math.hypot(*mean)/spread
            self.accumulated = self.accumulated+1 if score>4. else 0
            # Bound the variance from time-correlated ENU noise for any direction.
            stamps = np.array([s[0] for s in recent])
            rho = self.rho**(np.abs(stamps[:,None]-stamps[None,:])/.2)
            excess = float(rho.sum()-len(recent))*self.sigma**2/len(recent)**2
            adjusted = math.hypot(*mean)/math.sqrt(spread**2+max(0.,excess))
            self.adjusted = self.adjusted+1 if adjusted>4. else 0
            # Fit the most favorable time shift within the stated synchronization budget.
            # Use only optical motion for direction, scaled at the reported distance.
            start = recent[0][1]
            velocity = basis@(np.cross(basis[1],basis[0])-np.cross(start[1],start[0]))*d/(t-stamps[0])
            speed2 = float(velocity@velocity)
            dt = float(mean@velocity/speed2) if speed2>1.e-6 else 0.
            remaining = mean-velocity*min(self.bound,max(-self.bound,dt))
            minimum = math.hypot(*remaining)
            guarded = minimum/math.sqrt(spread**2+max(0.,excess))
            self.timed = self.timed+1 if guarded>4. else 0
            out.update(mean_right_m=float(mean[0]),mean_up_m=float(mean[1]),score_sum=score,
                       adjusted_score=adjusted,assumed_correlation=self.rho,
                       mean_transverse_m=math.hypot(*mean),min_transverse_m=minimum,
                       clock_bound_s=self.bound,best_time_shift_s=dt if speed2>1.e-6 else None,
                       time_guarded=self.timed>=2,time_score=guarded,
                       assessment=('spatial_mismatch' if self.timed>=2 else
                                   'timing_ambiguous' if self.adjusted>=2 else
                                   'pending' if adjusted>4. else 'no_persistent_transverse_mismatch'),
                       accumulated=self.accumulated>=2,correlation_adjusted=self.adjusted>=2)
        else:
            self.accumulated = self.adjusted = self.timed = 0
        if fit:
            out['constant_offset'] = solve(self.samples,self.sigma,self.rho)
        if o.get('metric') is not None:
            out['span_enu_m'] = np.subtract(p,o['metric']['enu_m']).tolist()
        return out


class LinkedOffsets:
    """Attach diagnostics to historical links without changing association or optical estimates."""
    def __init__(self,sigma,correlation=.9,clock_bound_s=.25,report_hz=5):
        self.sigma = sigma
        self.correlation = correlation
        self.bound = clock_bound_s
        self.hz = report_hz
        self.expire = max(.65,Offset(sigma,correlation=correlation,clock_bound_s=clock_bound_s,
                                     report_hz=report_hz).max_gap+.065)
        self.monitors = {}

    def update(self,t,obs,checks,reports):
        self.monitors = {k:v for k,v in self.monitors.items() if t-v.last<self.expire}
        # Dropped associations must not be revived when a local track number is reused.
        for r in checks:
            if r['report_id'] is None:
                self.monitors = {k:v for k,v in self.monitors.items() if k[0]!=r['track']}
        for o,r in zip(obs,checks,strict=True):
            if 'residual' not in r:
                continue
            key = (o['track'],r['report_id'])
            if r['support']=='competing':
                self.monitors.pop(key,None)
                continue
            if key not in self.monitors:
                self.monitors[key] = Offset(self.sigma,correlation=self.correlation,
                                            clock_bound_s=self.bound,report_hz=self.hz)
            d = self.monitors[key].step(r['packet_t'],o,reports[key[1]]['enu'])
            fit = d.get('constant_offset')
            if fit and fit['status']!='conditional':
                d['constant_offset'] = {k:v for k,v in fit.items() if k in
                                        ('status','duration_s','samples','worst_sigma_m','normalized_scatter')}
            r['displacement'] = d
