"""Audit signed image evidence for an accepted along-track change at 1 Hz."""
import argparse
from collections import deque
import json
from math import hypot
from pathlib import Path
from statistics import median
import sys

from .arrival import lines
from .epoch_bias import BiasMonitor,reader
from .epoch_shift import HISTORY
from .freshness import measure
from .sparse_motion import dot,unit

METHODS = ('motion','level','contrast','both','scaled','history','strong')


def trail(camera,key,fix):
    """Median of projected offsets on the last 200 ms of delivered exposures."""
    if key is None or not fix.speed:
        return None
    rows = camera.window(fix.t-.20,fix.t)
    if len(rows)<4:
        return None
    offsets = []
    for t,_,epoch,obs in rows:
        basis = obs.get(key[0])
        if epoch!=key[1] or not basis or basis[0]!=key[2]:
            return None
        raw = measure(fix.point,basis)
        across = dot(fix.speed,basis[2]),dot(fix.speed,basis[3])
        rate = hypot(*across)
        if raw is None or rate<.06*hypot(*fix.speed):
            return None
        offsets.append(dot(raw,across)/rate+(t-fix.t)*rate)
    return median(offsets)


def checks(buffer,history,k,size):
    """Only an uninterrupted optical association can supply image evidence."""
    fixes,links,raw = zip(*buffer)
    current = links[-1]
    if (not current or any(v!=current for v in links[k-2:]) or
            any(v is None for v in raw[k:])):
        return {}
    sign = 1 if size>0 else -1
    level = sign*median(raw[k:])
    result = dict(level=level>2.)
    def stats(values):
        before = [sign*v for v,key in zip(values[:k],links[:k]) if key==current and v is not None]
        after = values[k:]
        if len(before)<2 or any(v is None for v in after):
            return None
        return median(before),[sign*v for v in after]
    plain = stats(raw)
    if not plain:
        return result
    old,_ = plain
    delta = level-old
    result.update(contrast=delta>2.,both=level>2. and delta>2.)
    axis = unit(fixes[-1].speed)
    eye = current[0][2]
    line = unit([a-b for a,b in zip(fixes[-1].point,eye)])
    if not line or not axis:
        return result
    projected = abs(size)*max(0.,1.-dot(axis,line)**2)**.5
    limit = max(1.25,.5*projected)
    result['scaled'] = min(level,delta)>limit
    smooth = stats(list(history))
    if smooth is not None:
        centre,samples = smooth
        value = median(samples)
        result['history'] = min(value,value-centre)>limit
        result['strong'] = (min(value,value-centre)>max(2.5,.6*projected)
                            and sum(v>1. for v in samples)>=2)
    return result


class ImageMonitor(BiasMonitor):
    def __init__(self):
        super().__init__()
        self.history = deque(maxlen=HISTORY)

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        row['support'] = {}
        if not self.buffer:
            self.history.clear()
            return row
        if len(self.buffer)==1:
            self.history.clear()
        link = self.buffer[-1][1]
        self.history.append(trail(camera,self.key,fix) if link else None)
        if len(self.buffer)!=len(self.history):
            raise RuntimeError('history mismatch')
        if row['bias_checked']:
            step = row['change']
            row['support'] = dict(motion=True,**checks(self.buffer,self.history,
                                                       step['before'],step['estimate_m']))
        return row


def benchmark(repeats):
    from time import perf_counter
    import numpy as np
    from .epoch_demo import events,load,CLIPS,CASES
    if repeats<1:
        raise ValueError('expected positive repeat count')
    tapes = [events(load(label),case) for label in CLIPS for case in CASES]
    times = {'original':[],'visual':[]}
    for i in range(repeats+1):
        for j,tape in enumerate(tapes):
            order = list(times)
            if (i+j)%2:
                order.reverse()
            for mode in order:
                start = perf_counter()
                stream = reader('DEMO')
                if mode=='visual':
                    stream.monitor = ImageMonitor()
                list(stream.run(tape))
                if i:
                    times[mode].append((perf_counter()-start)*1000.)
    return {m:dict(n=len(v),median_ms=round(float(np.median(v)),3),
                   p95_ms=round(float(np.percentile(v,95)),3)) for m,v in times.items()}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id')
    p.add_argument('--benchmark',type=int)
    args = p.parse_args()
    if args.benchmark:
        print(json.dumps(benchmark(args.benchmark)))
        sys.exit(0)
    if not args.id:
        p.error('give a target --id or use --benchmark')
    stream = reader(args.id)
    stream.monitor = ImageMonitor()
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
        for row in stream.run(lines(f)):
            print(json.dumps(row,allow_nan=False),flush=True)
