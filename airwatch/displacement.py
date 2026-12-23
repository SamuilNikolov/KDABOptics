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


def solve(samples):
    """Fit a constant ENU report bias. Independent position noise, shared boresight sensitivity."""
    if len(samples)<12 or samples[-1][0]-samples[0][0]<3.:
        return None
    times,bases,residuals,variance,systematic = zip(*samples)
    b = np.asarray(bases)
    y = np.asarray(residuals).ravel()
    design = b.reshape(-1,3)
    w = np.repeat(1./np.asarray(variance),2)
    gram = (design.T*w)@design
    values = np.linalg.eigvalsh(gram)
    if values[0]<=1.e-10*values[-1]:
        return dict(status='unobservable')
    cov = np.linalg.inv(gram)
    mapping = (cov@design.T)*w
    x = mapping@y
    e = y-design@x
    # Treat constant alignment error as shared across all observations in the window.
    bias = np.vstack([np.eye(2)*v for v in systematic])
    sensitivity = mapping@bias
    scale = max(1.,float((w*e)@e)/(len(y)-3))
    total = cov*scale+sensitivity@sensitivity.T
    sigma = float(np.sqrt(np.linalg.eigvalsh(total)[-1]))
    status = 'weak_geometry' if sigma>50. else 'inconsistent' if scale>4. else 'conditional'
    return dict(status=status,enu_m=x.tolist(),horizontal_m=math.hypot(x[0],x[1]),
                vertical_m=float(x[2]),worst_sigma_m=sigma,component_sigma_m=np.sqrt(total.diagonal()).tolist(),
                normalized_scatter=scale,samples=len(times),duration_s=float(times[-1]-times[0]))


class Offset:
    """Single historical link. A scale estimate never enters the bearing calculation."""
    def __init__(self,report_sigma_m=3.,optical_sigma_deg=.02,alignment_sigma_deg=.015):
        if not all(math.isfinite(v) and v>=0 for v in (report_sigma_m,optical_sigma_deg,alignment_sigma_deg)):
            raise ValueError('uncertainties must be finite and nonnegative')
        if not report_sigma_m and not optical_sigma_deg:
            raise ValueError('provide a nonzero random uncertainty')
        self.sigma = report_sigma_m
        self.random = math.radians(optical_sigma_deg)
        self.fixed = math.radians(alignment_sigma_deg)
        self.samples = deque(maxlen=256)
        self.last = -math.inf
        self.single = self.accumulated = self.angular = 0

    def step(self,t,o,p,*,fit=True):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('expected a new report timestamp')
        projected = project(o,p)
        if t-self.last>.45 or projected is None:
            self.samples.clear()
            self.single = self.accumulated = self.angular = 0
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
                   accumulated=False)
        recent = [s for s in self.samples if t-s[0]<=2.+1.e-7]
        if len(recent)>=6 and t-recent[0][0]>=.9:
            # A short vector sum retains direction. Do not count alignment bias as
            # independent noise on repeated frames.
            mean = np.mean([s[2] for s in recent],axis=0)
            spread = math.sqrt(sum(s[3] for s in recent)+sum(s[4] for s in recent)**2)/len(recent)
            score = math.hypot(*mean)/spread
            self.accumulated = self.accumulated+1 if score>4. else 0
            out.update(mean_right_m=float(mean[0]),mean_up_m=float(mean[1]),score_sum=score,
                       accumulated=self.accumulated>=2)
        else:
            self.accumulated = 0
        if fit:
            out['constant_offset'] = solve(self.samples)
        if o.get('metric') is not None:
            out['span_enu_m'] = np.subtract(p,o['metric']['enu_m']).tolist()
        return out


class LinkedOffsets:
    """Attach diagnostics to historical links without changing association or optical estimates."""
    def __init__(self,sigma):
        self.sigma = sigma
        self.monitors = {}

    def update(self,t,obs,checks,reports):
        self.monitors = {k:v for k,v in self.monitors.items() if t-v.last<.65}
        for o,r in zip(obs,checks,strict=True):
            if 'residual' not in r:
                continue
            key = (o['track'],r['report_id'])
            if r['support']=='competing':
                self.monitors.pop(key,None)
                continue
            if key not in self.monitors:
                self.monitors[key] = Offset(self.sigma)
            r['displacement'] = self.monitors[key].step(r['packet_t'],o,reports[key[1]]['enu'])
