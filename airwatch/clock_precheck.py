"""Apply a hypothetical state timestamp before camera gating and compare post-hoc correction."""
import argparse
from collections import deque
import csv
from dataclasses import replace
from datetime import datetime
from functools import partial
import math
from pathlib import Path
from statistics import median
import time

import numpy as np

from . import clock_witness as late
from . import coherence_run as run
from . import geometry_control as geometry

CLOCKS = ('independent','noise100','drop20','jump_late','echo','constant_bias','noise200')
FILTERS = ('noise100','drop20','noise200')
METHODS = ('raw','median','center')


class Correction:
    """State local to one causal stream. Only measured positions and reported velocities."""
    def __init__(self,method):
        if method not in METHODS:
            raise ValueError('unknown rule')
        self.method = method
        self.window = deque(maxlen=3)
        self.origin = []
        self.last = None

    def shift(self,epoch,stamp):
        if not math.isfinite(epoch):
            raise ValueError('invalid epoch')
        if self.last is not None and epoch<=self.last:
            return 0.
        self.last = epoch
        if not math.isfinite(stamp):
            return 0.
        age = epoch-stamp
        if self.method=='center':
            if len(self.origin)<3:
                self.origin.append(age)
            age -= median(self.origin)
        if self.method=='median':
            self.window.append((epoch,age))
            age = median(v for t,v in self.window if epoch-t<=3.)
        return age

    def apply(self,fix,stamp):
        dt = self.shift(fix.t,stamp)
        if not dt:
            return fix
        point = tuple(p+dt*v for p,v in zip(fix.point,fix.speed,strict=True))
        return replace(fix,point=point)


class Precheck(run.base.Capture):
    def __init__(self,method,readings):
        super().__init__()
        self.corrector = Correction(method)
        self.readings = readings

    def push(self,fix,camera,now):
        stamp = self.readings[fix.t,fix.arrival]
        return super().push(self.corrector.apply(fix,stamp),camera,now)


def outcome(triplet,readings=None):
    events = [triplet[k] for k in ('0','1','-1')]
    def estimate_for(event):
        if event is None:
            return None
        if readings is None:
            return event['first']['estimate']
        return late.decisions(event,dict(test=readings))['test']
    estimates = [estimate_for(e) for e in events]
    flags = [v is not None and abs(v)>15. for v in estimates]
    rows = []
    for sign,event,estimate,flag in zip((0,1,-1),events,estimates,flags,strict=True):
        ok = bool(sign and flag and not flags[0] and event['verified'] and
                  not event['early'] and sign*estimate>0)
        accurate = ok and abs(estimate-sign*geometry.SHIFT)<=5.
        rows.append((event is None,event is not None and estimate is None,flag,ok,accurate))
    return np.asarray(rows,int)


def methods(clock):
    yield 'raw'
    if clock in FILTERS:
        yield 'median'
    if clock in ('constant_bias','noise100'):
        yield 'center'


def trial(seed,fraction,stop):
    scene = geometry.scene(seed,fraction)
    for case,start,source,events,truth in run.base.schedules(scene,geometry.NAME,seed,geometry.CASES):
        selected,_,_,_ = run.base.dispatch(scene,events,'key_carry')
        for lag in (0.,.5):
            data = geometry.aged(source,start) if lag else source
            readings = late.clocks(seed,source,selected,truth,start,lag)
            def replay(factory):
                if stop():
                    raise InterruptedError('deadline or requested stop')
                return run.base.sample(scene,data,selected,truth,start,geometry.SHIFT,case,seed,
                                       geometry.NAME,factory=factory,audit=run.history)
            baseline = replay(run.base.Capture)
            for clock in CLOCKS:
                values = readings[clock]
                key = (fraction,case,lag,clock)
                yield (*key,'late'),outcome(baseline,values)
                for method in methods(clock):
                    candidate = replay(partial(Precheck,method,values))
                    yield (*key,method),outcome(candidate)


def summary(groups,count):
    for key,records in groups.items():
        f,case,lag,clock,method = key
        if len(records)!=count:
            raise ValueError('incomplete comparisons')
        data = np.stack(records)
        base = np.stack(groups[f,case,lag,clock,'late'])
        for i,arm in enumerate(late.ARMS):
            j = 2 if i==0 else 3
            a,b = data[:,i,j],base[:,i,j]
            delta = 100.*(a-b).reshape(-1,3).mean(axis=1)
            missing,abstained,released,paired,accurate = map(int,data[:,i].sum(axis=0))
            yield dict(fraction=f,case=case,lag_s=lag,clock=clock,method=method,arm=arm,n=count,
                       no_candidate=missing,too_few_stamps=abstained,released=released,
                       paired=paired if i else '',within5=accurate if i else '',
                       added=int((a>b).sum()),lost=int((a<b).sum()),
                       delta_pp=round(delta.mean(),4),paired_se_pp=round(
                           delta.std(ddof=1)/np.sqrt(len(delta)),4) if len(delta)>1 else '')


def study(folder,count,until):
    if count<=0 or count%3:
        raise ValueError('need balanced offsets')
    groups = {}
    def stop():
        return time.time()>=until or run.stopped(folder)
    for i in range(count):
        for f in late.VIEWS:
            for key,row in trial(7500000+i,f,stop):
                groups.setdefault(key,[]).append(row)
        if (i+1)%15==0:
            print('Completed timing draws',i+1,flush=True)
    return list(summary(groups,count))


def verify_reference(rows,reference):
    """Require every repeated first-response baseline to match the earlier published study."""
    keys = ('fraction','case','lag_s','clock','arm')
    fields = ('n','no_candidate','too_few_stamps','released','paired','within5')
    def index(data):
        result = {}
        for row in data:
            key = tuple(str(row[k]) for k in keys)
            if key in result:
                raise ValueError('duplicate baseline row')
            result[key] = tuple(str(row[f]) for f in fields)
        return result
    baseline = index(r for r in rows if r['method']=='late')
    expected = index(r for r in reference if r['clock'] in CLOCKS)
    if not baseline or baseline!=expected:
        raise ValueError('age correction baseline changed')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--reference',type=Path,help='earlier aggregate for the same draw count')
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    rows = study(a.folder,a.count,a.until.timestamp())
    if a.reference:
        with a.reference.open(encoding='utf8',newline='') as f:
            verify_reference(rows,csv.DictReader(f))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
