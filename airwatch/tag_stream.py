"""Single-target research replay with a separate position measurement timestamp."""
import argparse
from collections import deque
from dataclasses import replace
import json
from pathlib import Path
import sys

import numpy as np

from . import tag_adapt as adapt
from .arrival import lines,seconds
from .epoch_shift import HISTORY,GAP
from .freshness import Stream,decode,triple
from .ray_path import PathMonitor
from .rebound import FEATURES,POLICIES,fit
from .rebound_trials import FIELDS,observed
from .state_stamp import project


class Prefix:
    """One camera association. Return current limits only, never propagate an alarm."""
    def __init__(self,method='adaptive',mode='common',spec=None):
        if method not in adapt.METHODS or mode not in adapt.MODES:
            raise ValueError('unknown calibration or rule')
        self.method,self.mode = method,mode
        self.model = adapt.validate(json.loads(adapt.MODEL.read_text()) if spec is None else spec)
        self.history = deque(maxlen=HISTORY)

    def push(self,observation):
        row = np.asarray(observation,float)
        if (row.shape!=(len(FIELDS),) or not np.isfinite(row).all()
                or row[0] not in (0.,1.) or row[1] not in (0.,1.)):
            raise ValueError('invalid observation')
        if not row[0] or row[1]:
            self.history.clear()
        if not row[0]:
            return None
        if self.history:
            dt = row[2]-self.history[-1][2]
            if dt<=0.:
                raise ValueError('expected increasing comparison epochs')
            if not .25<=dt<=GAP:
                self.history.clear()
        self.history.append(tuple(row))
        n = len(self.history)
        if n<5:
            return None
        rows = np.array(self.history)
        value = fit(rows)
        if value is None:
            return None
        x = np.zeros((n,len(POLICIES),len(FEATURES)))
        x[-1] = value.astype('<f4')
        q = adapt.prepare(rows,x,np.array([n]))
        if not q['active'][-1]:
            return None
        d = float(adapt.apply(q,self.model,self.mode)[self.method][-1])
        point = q['v']['point'][-1]
        estimate = float(np.sign(d)*max(abs(d),np.sign(d)*point)) if abs(d)>10. else None
        return dict(signed_lower_m=d or 0.,estimate_m=estimate,linked_fixes=n,
                    motion_scatter_m=float(q['v']['split'][-1]))


def measured(row,now):
    """The attached sample time must be distinct in meaning from position_t."""
    if 'seen_pos' in row or 'position_t' not in row or 'position_sample_s' not in row:
        raise ValueError('supply position_t and an independent position_sample_s')
    if type(row.get('position_token'))!=int or not 0<=row['position_token']<2**63:
        raise ValueError('expected an integer position token')
    fix = decode(row,now,.6)
    sample = seconds(row['position_sample_s'])
    if (fix.point is None or fix.speed is None or not -.75<=fix.t-sample<=2.
            or ('velocity_t' in row and (seconds(row['velocity_t'])>row['t']
                or abs(row['velocity_t']-sample)>.5))):
        return replace(fix,point=None,speed=None)
    point = project(fix.point,fix.speed,fix.t,sample)
    return replace(fix,point=triple(point))


class Replay(Stream):
    """Delivered frames must already include the optical reference correction."""
    def __init__(self,target,method='adaptive',mode='common'):
        super().__init__(target,1,.6)
        self.monitor = PathMonitor()
        self.rule = Prefix(method,mode)
        self.tokens = {}
        self.origin = None

    def release(self,now,inclusive):
        for row in super().release(now,inclusive):
            if self.origin is None:
                self.origin = now
            observation = observed(self.monitor,self.origin)
            result = self.rule.push(observation)
            sample = dict(kind='measured_limit',decision_s=now,comparison_s=row['t'],
                          method=self.rule.method,calibration=self.rule.mode,
                          state='insufficient_evidence',signed_lower_m=None,estimate_m=None)
            if result is not None:
                d = result['signed_lower_m']
                state = ('ahead' if d>0. else 'behind') if abs(d)>10. else 'unresolved'
                sample.update(result,state=state,exposure_s=self.origin+observation[9])
            yield sample

    def run(self,events):
        for event in events:
            now = seconds(event['arrival_s'])
            if now<self.now:
                raise ValueError('expected nondecreasing arrival times')
            if event['kind']!='report':
                yield from super().run([event])
                continue
            self.now = now
            yield from self.release(now,False)
            row = event['data']
            if row['id']!=self.target:
                continue
            fix = measured(row,now)
            self.tokens = {k:v for k,v in self.tokens.items() if now-v[0]<=6.}
            token = row['position_token']
            signature = fix.t,fix.point,fix.speed,fix.uncertainty,row['position_sample_s']
            if token in self.tokens:
                if self.tokens[token][1]!=signature:
                    raise ValueError('position token reused with different data')
                self.counts['repeated_token'] += 1
                continue
            if len(self.tokens)>=64:
                raise ValueError('unexpected 1 Hz position volume')
            self.tokens[token] = now,signature
            self.queue(fix)


def demo(amount):
    """Synthetic straight pass with a step in age, calibrated bearings and 1 Hz reports."""
    from sitegeo import llh
    if not np.isfinite(amount) or abs(amount)>120.:
        raise ValueError('use a simulated shift within 120 m')
    eye = np.array([0.,0.,18.])
    velocity = np.array([55.,0.,0.])
    def point(t):
        return np.array([-400.,1600.,100.])+t*velocity
    events = []
    rng = np.random.default_rng(91)
    for i in range(321):
        t = i/20.
        ray = point(t)-eye+rng.normal(0.,.3,3)
        obs = dict(track=1,eye_enu=eye.tolist(),ray_enu=(ray/np.linalg.norm(ray)).tolist())
        events.append(dict(kind='frame',arrival_s=t+.04,
                           data=dict(t=t,epoch=1,observations=[obs])))
    for i in range(16):
        t = i+.2
        sample = t-(1. if i>=7 else .2)
        position = point(sample)+rng.normal(0.,1.,3)
        if i>=8:
            position[0] += amount
        lon,lat,h = llh(position).tolist()
        data = dict(id='DEMO',position_token=i,position_t=t,t=t+.1,
                    position_sample_s=sample+rng.normal(0.,.05),
                    velocity_enu_mps=velocity.tolist(),lon=lon,lat=lat,h=h)
        events.append(dict(kind='report',arrival_s=t+.35,data=data))
    events.append(dict(kind='tick',arrival_s=16.1))
    return sorted(events,key=lambda x:x['arrival_s'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--demo',type=float,metavar='METRES')
    src.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--calibration',choices=adapt.MODES,default='common')
    p.add_argument('--method',choices=adapt.METHODS,default='adaptive')
    a = p.parse_args()
    if a.events and not a.id:
        p.error('choose a target with --id')
    replay = Replay('DEMO' if a.demo is not None else a.id,a.method,a.calibration)
    def emit(events):
        for result in replay.run(events):
            print(json.dumps(result,allow_nan=False),flush=True)
    if a.demo is not None:
        emit(demo(a.demo))
    elif str(a.events)=='-':
        emit(lines(sys.stdin))
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            emit(lines(f))
