"""Verify combined outputs and measure local CPU cost after optical inference."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

from . import elevation_stream, rate_stream, step_stream
from .arrival import ArrivalQueue
from .delivery_replay import arrivals, verified_inputs
from .rate_example import events as example
from .reserve_protocol import identifier
from .track_stream import stream

DELIVERY = (('prompt',250),('bursty',250),('slow',250),('slow',800))


def channel(output,key):
    return [row for frame in output for row in frame[key]]


def verify(events,target,hold,output):
    for key,engine in [('velocity',rate_stream),('height',elevation_stream),('reports',step_stream)]:
        extra = dict(extended=True) if key=='velocity' else {}
        original = list(engine.stream(events,ArrivalQueue(hold),target,**extra))
        actual = channel(output,key)
        if key=='reports':
            original = channel(original,key)
            actual = [a.get('trajectory',a) for a in actual]
        for a,b in zip(actual,original,strict=True):
            if any(k not in a or a[k]!=v for k,v in b.items()):
                raise ValueError(f'{key} comparison differs at {b["t"]}')


def timed(events,target,hold):
    queue = ArrivalQueue(hold)
    it = stream(events,queue,target)
    elapsed,output = [],[]
    start = before = perf_counter_ns()
    for row in it:
        # Measure JSON serialization. Input JSON parsing, output dispatch and
        # event construction are outside this in-process benchmark.
        json.dumps(row,allow_nan=False,separators=(',',':'))
        now = perf_counter_ns()
        elapsed.append((now-before)/1.e6)
        output.append(row)
        before = perf_counter_ns()
    return output,elapsed,(perf_counter_ns()-start)/1.e6,dict(queue.counts)


def benchmark(events,target,hold_ms,repeats):
    if not 1<=repeats<=20:
        raise ValueError('choose 1 to 20 repeats')
    hold = hold_ms/1000.
    output,_,_,counts = timed(events,target,hold)
    verify(events,target,hold,output)
    signature = identifier(output)
    timings,totals = [],[]
    for _ in range(repeats):
        rows,samples,total,stats = timed(events,target,hold)
        if identifier(rows)!=signature or stats!=counts:
            raise ValueError('non-repeatable replay')
        timings.extend(samples)
        totals.append(total)
    released = counts.get('reports_released',0)
    if any(len(channel(output,k))!=released for k in ('reports','height','velocity')):
        raise ValueError('incomplete target output')
    positions = channel(output,'reports')
    velocity = channel(output,'velocity')
    height = channel(output,'height')
    start = output[0]['t']
    def onset(method):
        return next((round(f['decision_s']-start,4) for f in output for p in f['reports']
                    if p.get('regions',{}).get(method,{}).get('persistent')),None)
    return dict(target=target,hold_ms=hold_ms,repeat=repeats,verified=True,
                input_hash=identifier(events),output_hash=signature,counts=counts,
                support=dict(Counter(r['support'] for r in positions)),
                first_nominal_s=onset('nominal'),first_fast_s=onset('fast'),
                step_peaks=sum(r.get('trajectory',{}).get('peak',{}).get('adjusted',False) for r in positions),
                velocity=dict(Counter(r['status'] for r in velocity)),
                scale_conflicts=sum(r.get('scale_conflict') is True for r in velocity),
                height=dict(Counter(r['status'] for r in height)),
                elapsed_ms=round(median(totals),4),
                output_ms_p50_p95_p99=np.percentile(timings,[50,95,99]).round(5).tolist())


def run(root,repeats):
    baseline = verified_inputs(root/'SingleOffset835')
    for profile,hold in DELIVERY:
        for kind,target in [('squall','S04'),('diamond','A')]:
            data = (arrivals(*baseline,profile,0) if target=='S04' else
                    example(root/'Cadence836','WX_Heavy_departure_DA42','speed10',0,profile,'radial150'))
            yield dict(scene=kind,profile=profile,**benchmark(data,target,hold,repeats))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--repeats',type=int,default=3)
    a = p.parse_args()
    for row in run(a.root,a.repeats):
        print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
