"""Challenge a displacement against velocity errors over any part of the window."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines
from .epoch_shift import EpochMonitor,EpochStream


def contrast(fixes,model,noise):
    """Difference between discontinuous and continuous least-squares fits.

    Continuous alternatives include an unknown velocity offset already
    present at the left edge, one beginning inside and one ending inside.
    Both families have an intercept and one free amplitude.
    """
    t = np.array([f.t for f in fixes])
    t -= t[0]
    p = np.array([f.point for f in fixes])
    v = np.array([f.speed for f in fixes])
    axis = np.mean(v,axis=0)
    axis /= np.linalg.norm(axis)
    speed = v@axis
    residual = (p-p[0])@axis
    residual[1:] -= np.cumsum(np.diff(t)*.5*(speed[:-1]+speed[1:]))
    # Center in the metric implied by the jitter and position scales.
    st,sp,_ = noise
    w = 1./(sp**2+(speed*st)**2)
    y = residual-np.average(residual,weights=w)
    onset = model['before']
    split = np.arange(len(t))>=onset
    knots = np.r_[t[1:-1],.5*(t[1:]+t[:-1])]
    left = np.minimum(t[:,None],knots)
    x = np.column_stack((split,t,left,t[:,None]-left))
    x -= np.average(x,weights=w,axis=0)
    den = (w[:,None]*x*x).sum(axis=0)
    coeff = (w*y)@x/den
    scores = coeff**2*den
    k = 1+int(np.argmax(scores[1:]))
    return dict(advantage=float(scores[0]-scores[k]),alternate_bias_mps=float(-coeff[k]),
                uncorrelated_step_m=float(coeff[0]))


class BiasMonitor(EpochMonitor):
    def push(self,fix,camera,now):
        r = super().push(fix,camera,now)
        r.update(bias_checked=False,guarded=False,image_checked=False)
        if r['abrupt_step']:
            m = r['change']
            c = contrast([f for f,_,_ in self.buffer],m,self.noise)
            m.update(c)
            r['bias_checked'] = c['advantage']>4. and c['uncorrelated_step_m']*m['estimate_m']>0.
            r['guarded'] = r['bias_checked'] and not m['clock_step_compatible']
            r['image_checked'] = r['bias_checked'] and r['camera_support']
            if not r['bias_checked']:
                r['interpretation'] = 'velocity_bias_plausible'
        return r


def reader(target,sigma_t=.09,sigma_m=3.,sigma_v=.5,step_budget=.6):
    s = EpochStream(target,sigma_t,sigma_m,sigma_v,step_budget)
    s.monitor = BiasMonitor(sigma_t,sigma_m,sigma_v,step_budget)
    return s


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True)
    p.add_argument('--events',type=Path)
    p.add_argument('--timing-sigma-ms',type=float,default=90.)
    p.add_argument('--position-sigma-m',type=float,default=3.)
    p.add_argument('--velocity-sigma-mps',type=float,default=.5)
    p.add_argument('--clock-step-ms',type=float,default=600.)
    args = p.parse_args()
    stream = reader(args.id,args.timing_sigma_ms/1000.,args.position_sigma_m,
                    args.velocity_sigma_mps,args.clock_step_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for row in stream.run(lines(src)):
            print(json.dumps(row,allow_nan=False),flush=True)
    print(json.dumps(dict(stream.counts,pending_reports=len(stream.pending),health=stream.health())),file=sys.stderr)
