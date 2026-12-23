"""Causal 1 Hz estimates. Keep camera measurements and report consistency separate."""
import argparse
from collections import deque
import json
from math import hypot
from pathlib import Path
import sys

from .arrival import lines
from .freshness import Monitor, Stream, EPS, MAX_DELAY, MAX_UNCERTAINTY


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def unit(v):
    s = hypot(*v)
    return tuple(x/s for x in v) if s else None


def average(vectors):
    return tuple(sum(col)/len(col) for col in zip(*vectors,strict=True))


def difference(history,axis):
    """Mean last two minus mean preceding fixes after integrating velocity.

    Each time can vary independently in [t - uncertainty, t]. Accumulate
    coefficients before taking absolute values so inner endpoints cancel.
    """
    n = len(history)
    weights = [-1./(n-2)]*(n-2)+[.5,.5]
    velocities = [dot(f.speed,axis) for f in history]
    origin = dot(history[0].point,axis)
    delta = sum(w*(dot(f.point,axis)-origin) for w,f in zip(weights,history))
    coeff = [0.]*n
    for i in range(1,n):
        v = (velocities[i]+velocities[i-1])*.5*sum(weights[i:])
        delta -= v*(history[i].t-history[i-1].t)
        coeff[i-1] -= v
        coeff[i] += v
    corrections = [a*f.uncertainty for a,f in zip(coeff,history)]
    low = delta+sum(min(x,0.) for x in corrections)
    high = delta+sum(max(x,0.) for x in corrections)
    return delta,low,high


def along(history):
    """A conditional kinematic indication only. No bearing-based range claim."""
    if len(history)<4:
        return None
    axis = unit(history[-3].speed)
    if not axis or any(not 8.<=hypot(*f.speed)<=90. or
                       dot(f.speed,axis)<.94*hypot(*f.speed) for f in history):
        return None
    delta,lo,hi = difference(history,axis)
    limit = 11.+.5*max(0.,history[-1].t-history[0].t-5.)
    # Guard the proposed boundary against a lone bad last sample, an
    # isolated earlier outlier or a window still sliding over an old jump.
    a,b,c = history[-3:]
    def step(x,y):
        v = .5*(dot(x.speed,axis)+dot(y.speed,axis))
        return dot(y.point,axis)-dot(x.point,axis)-v*(y.t-x.t)
    first = step(a,b)
    second = first+step(b,c)
    def consistent(m):
        return ((m>limit and min(first,second)>6.) or
                (m < -limit and max(first,second)<-6.))
    flag = consistent(lo) if lo>0 else consistent(hi) if hi<0 else False
    return dict(axis_enu=axis,estimate_m=(lo+hi)*.5,timing_interval_m=(lo,hi),
                nominal_m=delta,nominal_flag=consistent(delta),flag=flag,
                timing_compatible=lo<=limit and hi>=-limit,
                last_before_s=a.t,first_after_s=b.t,samples=len(history))


def adjust(observation,age):
    raw,velocity,_ = observation
    return tuple(x+v*age for x,v in zip(raw,velocity))


class SparseMotion(Monitor):
    """Augment the original optical gate without changing its votes."""
    def __init__(self):
        super().__init__(hz=1)
        self.fixes = deque(maxlen=6)
        self.views = deque(maxlen=4)
        self.link = None

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['motion'] = None
        if (fix.point is None or now-fix.t>MAX_DELAY or fix.uncertainty>MAX_UNCERTAINTY
                or fix.speed is None or row['status']=='unchanged_fix'):
            self.fixes.clear()
        else:
            if self.fixes:
                prev = self.fixes[-1]
                dt = fix.t-prev.t
                if dt<.25 or dt>2.25+EPS or prev.point==fix.point:
                    self.fixes.clear()
            self.fixes.append(fix)
            row['motion'] = along(list(self.fixes))
        if row['status'] not in ('pending','discrepancy'):
            self.views.clear()
            self.link = None
            return row
        link = self.key,self.start
        if (link!=self.link or not self.views or
                fix.t-self.views[-1][2].t>self.gap+EPS):
            self.views.clear()
        self.link = link
        _,ray,right,up = camera.window(fix.t,fix.t)[0][3][self.key[0]]
        raw = row['right_up_m']
        projected = tuple(dot(fix.speed,a) for a in (right,up)) if fix.speed else (0.,0.)
        view = (raw,projected,fix)
        self.views.append(view)
        if (not row['alert'] or len(self.views)<2 or
                self.views[-2][2].t!=row['prior_vote_s']):
            return row
        pair = list(self.views)[-2:]
        row['paired_right_up_m'] = average([v[0] for v in pair])
        row['center_right_up_m'] = average([adjust(v,.5*v[2].uncertainty) for v in pair])
        row['rolling_right_up_m'] = average([adjust(v,.5*v[2].uncertainty) for v in self.views])
        row['refined_right_up_m'] = row['center_right_up_m']
        row['uses_depth_assumption'] = False
        # Optional transverse-only model. Use radial motion to infer an age
        # change only when the geometry is informative. Never use it in a vote.
        if len(self.fixes)>=4 and self.fixes[-2].t==pair[0][2].t and self.fixes[-1].t==fix.t:
            history = list(self.fixes)
            vr = dot(history[-3].speed,ray)
            if (abs(vr)>=12. and all(abs(dot(f.speed,ray)-vr)<.5*abs(vr) for f in history)
                    and all(f.uncertainty==fix.uncertainty for f in history)):
                offset = -difference(history,ray)[0]/vr
                budget = fix.uncertainty
                if abs(offset)<=budget+8./abs(vr):
                    age = .5*(budget+max(-budget,min(offset,budget)))
                    row['refined_right_up_m'] = average([adjust(v,age) for v in pair])
                    row['uses_depth_assumption'] = True
        return row


def reader(target,uncertainty=.6):
    stream = Stream(target,1,uncertainty)
    stream.monitor = SparseMotion()
    return stream


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--uncertainty-ms',type=int,default=600)
    args = p.parse_args()
    stream = reader(args.id,args.uncertainty_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for record in stream.run(lines(src)):
            print(json.dumps(record,allow_nan=False),flush=True)
    print(json.dumps(dict(stream.counts,pending_reports=len(stream.pending),health=stream.health())),file=sys.stderr)
