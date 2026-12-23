"""Contrast two apparent-span windows on one uninterrupted 5 Hz optical link."""
from collections import deque
import math

import numpy as np

from .clock_stream import released

METHODS = ('absolute', 'difference', 'ratio')
FRACTIONS = (0., .025, .05, .1, .2)
BOUNDS = (0., .25)
COUNT = 65
SIDE = 21


def interval(fit, fraction, clock):
    """Sensitivity to effective change of optical depth bias and unknown clock."""
    if not 0. <= fraction <= 1. or not 0. <= clock <= 1.:
        raise ValueError('invalid allowance')
    half = fit['noise_m'] + clock*fit['clock_mps'] + fraction*fit['scale_m']
    x = fit['estimate_m']
    return dict(low_m=x-half, high_m=x+half, sign=1 if x>half else -1 if x < -half else 0)


def contrast(times, axes, optical, reported, split, *, sigma=3., rho=.9, speed=100.):
    """Axes are the measured unit camera azimuths. Inputs are horizontal metres."""
    t, a, x, y = (np.asarray(v, float) for v in (times, axes, optical, reported))
    if (t.ndim != 1 or len(t)>2*SIDE or not isinstance(split, int)
            or not 1 <= split < len(t) or a.shape != (len(t), 2) or x.shape != t.shape
            or y.shape != t.shape or not all(np.isfinite(v).all() for v in (t,a,x,y))
            or np.any(np.diff(t)<=0.) or np.any(x<=0.)
            or np.any(np.abs(np.linalg.norm(a,axis=1)-1.)>1.e-6)
            or not 0.<=sigma<math.inf or not 0.<=rho<1. or not 0.<=speed<math.inf):
        raise ValueError('invalid contrast samples or model')
    # Use the same report and image indices in every comparison. No reported
    # coordinates enter either the optical scale or its relative weights.
    early, late = float(x[:split].mean()), float(x[split:].mean())
    corr = rho**(np.abs(t[:,None]-t[None,:])/.2)
    cov = sigma**2*corr*(a@a.T)
    result = {}
    for name, k in zip(METHODS, (0., 1., late/early), strict=True):
        w = np.full(len(t), 1./(len(t)-split))
        w[:split] = -k/split
        result[name] = dict(estimate_m=float(w@(y-x)), anchor_weight=k,
                            scale_m=late, clock_mps=speed*(1.+k),
                            noise_m=3.*math.sqrt(max(0.,float(w@cov@w))))
    return result


def measure(history):
    """65 consecutive fits. Compare the first and last 21 with no endpoint search."""
    if len(history)!=COUNT:
        raise ValueError('expected a complete linked history')
    groups = []
    for part in (history[:SIDE], history[-SIDE:]):
        keep = [r for r in part if r[4] is not None]
        if (len(keep)<17 or keep[-1][0]-keep[0][0]<3.4
                or np.max(np.diff([r[0] for r in keep]))>.65):
            return dict(status='insufficient_scale')
        groups.append(keep)
    split = len(groups[0])
    samples = groups[0]+groups[1]
    t, _, _, rays, spans, positions = zip(*samples)
    xy = np.asarray(rays)[:,:2]
    norm = np.linalg.norm(xy,axis=1)
    if np.any(norm<.05):
        return dict(status='outside_geometry')
    axes = xy/norm[:,None]
    x = norm*np.asarray(spans)
    y = np.sum(axes*np.asarray(positions)[:,:2],axis=1)
    return dict(status='estimated', stamps_s=list(t), split=split,
                estimates=contrast(t,axes,x,y,split))


class Monitor:
    def __init__(self):
        self.history = deque(maxlen=COUNT)
        self.last = -math.inf

    def push(self, t, point, fit):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('expected increasing report timestamps')
        q = self.history
        if fit['status']!='estimated' or not .1<=t-self.last<=.3:
            q.clear()
        self.last = t
        if fit['status']!='estimated':
            return dict(status=fit['status'])
        if fit['t']!=t or point is None:
            raise ValueError('missing or mismatched report')
        eye, ray, p = (np.asarray(x,float) for x in (fit['eye_enu'],fit['ray_enu'],point))
        span = fit.get('span_m')
        if (any(x.shape!=(3,) or not np.isfinite(x).all() for x in (eye,ray,p))
                or abs(np.linalg.norm(ray)-1.)>1.e-6 or span is not None and not 0.<span<math.inf):
            raise ValueError('invalid measurement')
        if q and (q[-1][1]!=fit['track'] or np.linalg.norm(q[0][2]-eye)>.01):
            q.clear()
        q.append((t,fit['track'],eye,ray,span,p-eye))
        result = dict(track=fit['track'], samples=len(q), from_s=q[0][0], duration_s=t-q[0][0])
        if len(q)<COUNT:
            return dict(status='warming_up',**result)
        if abs(result['duration_s']-12.8)>.1:
            return dict(status='irregular_cadence',**result)
        return dict(measure(list(q)),**result)


def stream(events,queue,target):
    monitor = Monitor()
    last = None
    for t,p,fit,when,sim,epoch in released(events,queue,target,5):
        if last!=epoch:
            monitor = Monitor()
            last = epoch
        row = monitor.push(t,p,fit)
        if 'estimates' in row:
            for model in row['estimates'].values():
                model['sensitivity'] = [
                    dict(fraction=f, clock_s=b, **interval(model,f,b))
                    for b in BOUNDS for f in FRACTIONS]
        yield dict(row,id=target,t=t,decision_s=when,simulated_flush=sim,epoch=epoch)


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    import sys
    from .arrival import ArrivalQueue, lines
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--id',required=True)
    parser.add_argument('--hold-ms',type=int,default=250)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for r in stream(lines(source),queue,args.id):
            print(json.dumps(r,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)
