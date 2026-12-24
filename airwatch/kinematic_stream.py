"""Causal single-aircraft clock diagnostics on normalized mixed events."""
import argparse
from collections import deque
from dataclasses import asdict
import json
from math import hypot
from pathlib import Path
import sys

from .arrival import lines
from .epoch_shift import EpochStream,optical
from .freshness import Monitor
from .gateway_bounds import Observation
from .gateway_fit import Sample
from .kinematic_clock import Bearing,EXPERIMENTS,evaluate
from .sparse_motion import dot,unit


class ClockMonitor(Monitor):
    """Retain delivered bearings from the current linked track only."""
    def __init__(self,models=('velocity',),scale=3.75):
        super().__init__(1)
        self.models = tuple(models)
        self.scale = scale
        self.history = deque(maxlen=12)
        self.rays = deque(maxlen=240)
        self.link = None
        self.audit = deque(maxlen=12)

    def add_camera(self,camera,link,now):
        if link!=self.link:
            self.rays.clear()
            self.link = link
        if not link:
            return
        (track,epoch,eye),start = link
        for t,(e,objects) in zip(camera.times,camera.frames,strict=True):
            if t<start or t>now or (self.rays and t-self.rays[-1].t<.09):
                continue
            axes = objects.get(track)
            if axes and e==epoch and axes[0]==eye:
                self.rays.append(Bearing(t,now,axes[1]))

    def evaluate(self,now,models=None):
        return evaluate(self.history,self.rays,now,
                        self.models if models is None else models,self.scale)

    def push(self,fix,camera,now):
        result = super().push(fix,camera,now)
        if result['status'] in ('unchanged_fix','no_fix','stale') or not fix.speed:
            self.history.clear()
            self.audit.clear()
            self.add_camera(camera,None,now)
            return dict(result,clock={})
        key = self.key if 'track' in result else None
        link = (key,self.start) if key else None
        self.add_camera(camera,link,now)
        offset = optical(camera,key,fix) if link else None
        across = None
        if offset is not None:
            line = unit([x-y for x,y in zip(fix.point,key[2])])
            if line:
                across = hypot(*fix.speed)*max(0.,1.-dot(line,unit(fix.speed))**2)**.5
        sample = Sample('target',fix.t,now,fix,bool(link))
        self.history.append(Observation(sample,link,offset,across))
        self.audit.append(result)
        estimates = self.evaluate(now)
        return dict(result,clock={m:asdict(a) if a else None for m,a in estimates.items()})


def stream(target,models=('velocity',),scale=3.75):
    adapter = EpochStream(target)
    adapter.monitor = ClockMonitor(models,scale)
    return adapter


def benchmark(repeats):
    from time import perf_counter
    import numpy as np
    from .epoch_demo import events,load,CLIPS,CASES
    if not 1<=repeats<=1000:
        raise ValueError('expected 1 to 1000 repeats')
    tapes = [events(load(name),case) for name in CLIPS for case in CASES]
    durations = {'velocity':[],'kinematic':[],'phase':[],'capped':[]}
    for i in range(repeats+1):
        for j,tape in enumerate(tapes):
            order = list(durations)
            if (i+j)%2:
                order.reverse()
            for m in order:
                start = perf_counter()
                list(stream('DEMO',[m]).run(tape))
                if i:
                    durations[m].append(1000.*(perf_counter()-start))
    return {m:dict(n=len(t),median_ms=round(float(np.median(t)),3),
                   p95_ms=round(float(np.percentile(t,95)),3)) for m,t in durations.items()}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id')
    p.add_argument('--benchmark',type=int)
    p.add_argument('--events',type=Path)
    p.add_argument('--models',choices=EXPERIMENTS,nargs='+',default=['velocity'])
    args = p.parse_args()
    if args.benchmark:
        print(json.dumps(benchmark(args.benchmark)))
        sys.exit(0)
    if not args.id:
        p.error('give a target --id or use --benchmark')
    adapter = stream(args.id,args.models)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
        for row in adapter.run(lines(f)):
            print(json.dumps(row,allow_nan=False),flush=True)
