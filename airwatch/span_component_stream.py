"""Conditional horizontal depth and up residuals for one linked 5 Hz arrival stream."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .clock_stream import Window, released
from .elevation_stream import solve
from .span_components import AXES, FRACTIONS, estimate, interval


class Monitor:
    """Keep a strict six-second bearing history and a subset with usable scale."""
    def __init__(self):
        self.window = Window()
        self.spans = {}

    def push(self,t,point,fit):
        row = self.window.push(t,point,fit)
        q = self.window.samples
        if not q:
            self.spans.clear()
            return row
        self.spans = {s:v for s,v in self.spans.items() if s>=q[0][0]}
        if fit.get('span_m') is not None:
            self.spans[t] = fit['span_m'],fit['exposure_s']
        row.update(span_samples=len(self.spans))
        return row

    def solve(self):
        q = self.window.samples
        if not q or q[-1][0]-q[0][0]<5.8999999 or len(q)<12:
            raise ValueError('incomplete bearing window')
        bearing = solve(self.window)
        samples = [(t,r,p,*self.spans[t]) for t,_,_,r,_,p,_,_ in q if t in self.spans]
        scale = estimate(*zip(*samples)) if samples else dict(status='insufficient_scale')
        if scale['status']=='estimated':
            scale['stamps_s'] = [s[0] for s in samples]
            for k in AXES:
                scale[k]['intervals'] = [interval(scale[k],f) for f in FRACTIONS]
        return dict(bearing_height=bearing, span=scale)


def stream(events,queue,target):
    state = Monitor()
    last = None
    for t,p,fit,when,sim,epoch in released(events,queue,target,5):
        if epoch!=last:
            last = epoch
            state = Monitor()
        row = dict(state.push(t,p,fit),id=target,t=t,decision_s=when,
                   simulated_flush=sim,epoch=epoch)
        if row['status']=='ready':
            row.update(state.solve())
        yield row


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--id',required=True)
    parser.add_argument('--hold-ms',type=int,default=250)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as f:
        for out in stream(lines(f),queue,args.id):
            print(json.dumps(out,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)
