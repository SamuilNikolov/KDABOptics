"""Estimate a short discontinuity in reported range relative to optical span.

At an established link, compare a step against possible smooth changes in
the range residual. Never infer range from bearing alone. Even on a quiet
track, a step in the span estimate can mimic a step in the reported range.
"""
import math
from statistics import median

import numpy as np

METHODS = ('medians','trend','robust')
SIZES = (3,5,8)


def contrast(times,values,method):
    """Equal packet counts before and after the candidate boundary."""
    t,y = np.asarray(times,float),np.asarray(values,float)
    if (t.ndim!=1 or t.shape!=y.shape or len(t)<6 or len(t)%2 or np.any(np.diff(t)<=0)
            or not np.isfinite(t).all() or not np.isfinite(y).all() or method not in METHODS):
        raise ValueError('invalid range history or method')
    n = len(t)//2
    if method=='medians':
        slope = 0.
    elif method=='trend':
        # Fit one common slope with separate intercepts on either side.
        x = t.reshape(2,n)
        x = x-x.mean(axis=1,keepdims=True)
        slope = float(np.sum(x*y.reshape(2,n))/np.sum(x*x))
    else:
        # Never differentiate across a possible jump. Ignore adjacent
        # samples when possible to reduce the effect of contour noise.
        slopes = [(y[j]-y[i])/(t[j]-t[i]) for a in (0,n) for i in range(a,a+n)
                  for j in range(i+max(1,n//2),a+n)]
        slope = float(median(slopes))
    z = y-slope*(t-t[n])
    center = np.median if method!='trend' else np.mean
    left,right = float(center(z[:n])),float(center(z[n:]))
    scale = float(np.median(np.abs(z-np.repeat([left,right],n))))*1.4826
    return dict(change_m=right-left,scatter_m=scale,slope_mps=slope)


def compare(history,half,method,hz=5):
    """Input is the most recent 2*half associated packets, in timestamp order."""
    if half not in SIZES or method not in METHODS or hz not in (1,2,5,10):
        raise ValueError('unsupported range comparison')
    if len(history)!=2*half:
        return dict(status='insufficient_history')
    t = np.array([p.stamp for p in history])
    if np.any(np.diff(t)<=0) or not np.isfinite(t).all():
        raise ValueError('non-increasing timestamps')
    if np.max(np.diff(t))>1.5/hz:
        return dict(status='gap')
    if any(p.observation is None or p.point is None or p.epoch is None for p in history):
        return dict(status='unavailable')
    if len({(p.epoch,p.observation['track']) for p in history})!=1:
        return dict(status='broken_link')
    obs = [p.observation for p in history]
    models = {o.get('visual_model') for o in obs}
    if len(models)!=1 or not all(models):
        return dict(status='unstable_type')
    if any((o.get('metric') or {}).get('method')!='frontal_span' for o in obs):
        return dict(status='missing_span')
    eyes = np.asarray([o['eye_enu'] for o in obs],float)
    spans = np.array([o['metric']['range_m'] for o in obs])
    if eyes.shape!=(len(obs),3) or not np.isfinite(eyes).all() or not all(0<v<math.inf for v in spans):
        raise ValueError('invalid optical input')
    if np.max(np.linalg.norm(eyes-eyes[0],axis=1))>.01:
        return dict(status='moving_camera')
    distance = np.linalg.norm(np.asarray([p.point for p in history])-eyes,axis=1)
    result = contrast(t,distance-spans,method)
    return dict(result,status='available',onset_s=float(t[half]),decision_s=history[-1].available,
                track=obs[0]['track'],model=obs[0]['visual_model'],
                frames=[p.frame for p in history],optical_change_m=contrast(t,spans,method)['change_m'],
                report_change_m=contrast(t,distance,method)['change_m'])
