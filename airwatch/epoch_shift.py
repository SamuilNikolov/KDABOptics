"""Causal 1 Hz conditional shift estimates with correlated receiver timing noise."""
import argparse
from collections import deque
import json
from math import hypot
from pathlib import Path
import sys

import numpy as np

from .arrival import lines,seconds
from .freshness import Stream,Monitor,measure,MAX_DELAY
from .sparse_motion import unit,dot

HISTORY = 12
GAP = 3.25
DEFAULT_Z = 4.4


def fit(times,points,velocities,sigma_t=.09,sigma_m=3.,sigma_v=.5):
    """GLS on first differences. The sample mean and a constant position bias disappear.

    Nominal time is the receiver position update epoch. A positive change
    means the reported point advanced farther than velocity predicts.
    """
    n = len(times)
    if n<5:
        return None
    dt = np.diff(times)
    if np.min(dt)<.25 or np.max(dt)>GAP:
        return None
    lengths = np.linalg.norm(velocities,axis=1)
    if lengths.min()<8. or lengths.max()>90.:
        return None
    axis = np.mean(velocities,axis=0)
    norm = np.linalg.norm(axis)
    if norm<1.:
        return None
    axis /= norm
    speeds = velocities@axis
    if (speeds<.94*lengths).any():
        return None
    rates = .5*(speeds[:-1]+speeds[1:])
    increments = np.diff(points,axis=0)@axis-rates*dt
    tau = np.abs(times[:,None]-times)
    # Colored spatial error, signed per-report jitter, unknown common phase.
    covariance = sigma_m**2*np.exp(-tau/1.90)
    covariance += np.outer(speeds,speeds)*(.05**2+sigma_t**2*np.exp(-tau/.52))
    cov = np.diff(np.diff(covariance,axis=0),axis=1)
    # Adjacent trapezoids share an endpoint. Also admit a common velocity bias.
    cov += .45**2*np.outer(dt,dt)
    q = (sigma_v*.5)**2
    np.fill_diagonal(cov,cov.diagonal()+2*q*dt**2+.1**2)
    off = np.arange(n-2)
    cov[off,off+1] += q*dt[:-1]*dt[1:]
    cov[off+1,off] = cov[off,off+1]
    # An abrupt change at position i contributes one impulse at increment i-1.
    precision = np.linalg.solve(cov,np.eye(n-1))
    rhs = precision@increments
    columns = np.arange(max(2,n-7),n-2)
    scores = rhs[columns]/np.sqrt(precision.diagonal()[columns])
    j = int(np.argmax(abs(scores)))
    k = int(columns[j])
    size = rhs[k]/precision[k,k]
    z = scores[j]
    scatter = max(0.,float((increments@rhs-z*z)/(n-2)))
    uncertainty = float(1./np.sqrt(precision[k,k]))
    # Competing explanation: a change of velocity bias induces a ramp in
    # the integrated displacement. Compare models on identical support.
    ramps = dt[:,None]*(np.arange(n-1)[:,None]>=columns)
    ramp_z = (ramps.T@rhs)/np.sqrt(np.sum(ramps*(precision@ramps),axis=0))
    return dict(first_after_s=float(times[k+1]),before=k+1,after=n-k-1,
                estimate_m=float(size),sigma_m=uncertainty,z=float(z),
                ramp_z=float(np.max(np.abs(ramp_z))),
                scatter=scatter,speed_mps=float(rates[k]),boundary_m=float(increments[k]),
                equivalent_lag_change_s=float(-size/rates[k]))


def candidate(model,threshold=DEFAULT_Z):
    if model is None:
        return False
    size = model['estimate_m']
    return (abs(model['z'])>=threshold and abs(size)>11. and model['scatter']<2.75 and
            model['boundary_m']*(1 if size>0 else -1)>5.)


def abrupt(model,threshold=DEFAULT_Z):
    return (candidate(model,threshold) and model['after']>=3 and
            abs(model['z'])>model['ramp_z'] and abs(model['boundary_m'])>8.)


def optical(camera,key,fix):
    if key is None or not fix.speed:
        return None
    samples = camera.window(fix.t,fix.t)
    if not samples:
        return None
    t,_,epoch,obs = samples[0]
    if epoch!=key[1] or key[0] not in obs or key[2]!=obs[key[0]][0]:
        return None
    basis = obs[key[0]]
    raw = measure(fix.point,basis)
    axis = unit(fix.speed)
    if not axis or raw is None:
        return None
    direction = (dot(axis,basis[2]),dot(axis,basis[3]))
    mag = hypot(*direction)
    if mag<.06:
        return None
    return dot(raw,direction)/mag+(t-fix.t)*mag*hypot(*fix.speed)


class EpochMonitor(Monitor):
    def __init__(self,sigma_t=.09,sigma_m=3.,sigma_v=.5,step_budget=.6):
        super().__init__(1)
        if not (.001<=sigma_t<=1. and .1<=sigma_m<=100. and
                .01<=sigma_v<=30. and 0.<=step_budget<=3.):
            raise ValueError('invalid timing, position, velocity or step uncertainty')
        self.noise = sigma_t,sigma_m,sigma_v
        self.step_budget = step_budget
        self.buffer = deque(maxlen=HISTORY)

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row.update(change=None,candidate=False,abrupt_step=False,camera_support=False,
                   interpretation='insufficient_evidence')
        if (not fix.point or not fix.speed or now-fix.t>MAX_DELAY or
                row['status'] in ('unchanged_fix','stale','no_fix')):
            self.buffer.clear()
            return row
        if self.buffer:
            prev = self.buffer[-1][0]
            if not .25<=fix.t-prev.t<=GAP or prev.point==fix.point:
                self.buffer.clear()
        link = (self.key,self.start) if self.key and 'track' in row else None
        offset = optical(camera,self.key,fix) if link else None
        self.buffer.append((fix,link,offset))
        if len(self.buffer)<5:
            return row
        history,links,offsets = zip(*self.buffer)
        model = fit(np.array([f.t for f in history]),np.array([f.point for f in history]),
                    np.array([f.speed for f in history]),*self.noise)
        if not model:
            return row
        k = model['before']
        size = model['estimate_m']
        # A discontinuous clock change can mimic an impulse even with low scatter.
        model['clock_step_compatible'] = abs(size)<=self.step_budget*model['speed_mps']+2*model['sigma_m']
        model['image_component_m'] = None
        if (link and all(l==link for l in links[k-2:]) and
                all(x is not None for x in offsets[k:])):
            values = offsets[k:]
            model['image_component_m'] = float(np.median(values))*(1 if size>0 else -1)
        row['change'] = model
        row['candidate'] = candidate(model)
        row['abrupt_step'] = abrupt(model)
        row['camera_support'] = row['abrupt_step'] and (model['image_component_m'] or 0.)>2.
        row['interpretation'] = ('no_step' if not row['candidate'] else
                                 'pending_or_ramp' if not row['abrupt_step'] else
                                 'clock_ambiguous' if model['clock_step_compatible'] else
                                 'beyond_clock_budget')
        return row


def normalize_report(row):
    """Use an explicit receiver epoch or position-specific age. Never use last contact."""
    t = seconds(row['t'])
    if 'seen_pos' in row and 'position_t' in row:
        raise ValueError('choose one source of position timing')
    if 'seen_pos' in row:
        age = seconds(row['seen_pos'])
        if age<0:
            raise ValueError('negative position age')
        if age>MAX_DELAY:
            return dict(row,position_valid=False)
        return dict(row,position_t=min(t,round(t-age,6)))
    if 'position_t' in row or not row.get('position_valid',True):
        return row
    return dict(row,position_valid=False)


class EpochStream(Stream):
    def __init__(self,target,sigma_t=.09,sigma_m=3.,sigma_v=.5,step_budget=.6):
        super().__init__(target,1,.6)
        self.monitor = EpochMonitor(sigma_t,sigma_m,sigma_v,step_budget)

    def run(self,events):
        def convert():
            for e in events:
                if e['kind']=='report' and e['data']['id']==self.target:
                    r = normalize_report(e['data'])
                    if r.get('position_valid',True) and not 0<=seconds(r.get('age_uncertainty_s',.6))<=2.:
                        r = dict(r,position_valid=False)
                    if r.get('position_valid',True) and 'velocity_t' in r:
                        stamp = seconds(r['velocity_t'])
                        if stamp>r['t']:
                            raise ValueError('velocity timestamp after snapshot')
                        if abs(stamp-r['position_t'])>.5:
                            r = dict(r,velocity_enu_mps=None,ground_speed_mps=None)
                    e = dict(e,data=r)
                yield e
        yield from super().run(convert())


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True)
    p.add_argument('--events',type=Path)
    p.add_argument('--timing-sigma-ms',type=float,default=90.)
    p.add_argument('--position-sigma-m',type=float,default=3.)
    p.add_argument('--velocity-sigma-mps',type=float,default=.5)
    p.add_argument('--clock-step-ms',type=float,default=600.)
    args = p.parse_args()
    stream = EpochStream(args.id,args.timing_sigma_ms/1000.,args.position_sigma_m,
                         args.velocity_sigma_mps,args.clock_step_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
        for row in stream.run(lines(f)):
            print(json.dumps(row,allow_nan=False),flush=True)
    print(json.dumps(dict(stream.counts,pending_reports=len(stream.pending),health=stream.health())),file=sys.stderr)
