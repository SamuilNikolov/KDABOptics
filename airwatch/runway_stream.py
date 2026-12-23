"""Opt-in conditional depth and height comparisons on local KDAB runway-restricted events."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import runway_bounds as model
from .arrival import ArrivalQueue,lines
from .clock_window import camera
from .window_stream import Positions


class Monitor:
    def __init__(self,target,width,rule):
        if not isinstance(target,str) or not 0<len(target)<=80 or width not in model.WIDTHS or rule not in model.RULES:
            raise ValueError('provide a target and explicit runway assumptions')
        self.target = target
        self.width = width
        self.rule = rule
        self.history = deque(maxlen=3)
        self.eye = None
        self.epoch = None

    def observe(self,frame):
        if self.epoch!=frame.get('epoch'):
            self.history.clear()
            self.eye = None
            self.epoch = frame.get('epoch')
        obs = frame['observations']
        if not obs:
            return None
        eye = np.asarray(obs[0]['eye_enu'],float)
        _,rays = camera([frame],eye)
        if self.eye is not None and not np.array_equal(self.eye,eye):
            self.history.clear()
        self.eye = eye.copy()
        return rays[0]

    def emit(self,stamp,point,frame=None,rays=None):
        d = frame['delivery'] if frame else {}
        out = dict(id=self.target,t=stamp,decision_s=d.get('decision_s'),simulated_flush=d.get('simulated_flush',False),
                   exposure_s=frame['t'] if frame else None,rule=self.rule,half_width_m=self.width,
                   runway_assumed=True,identity_assigned=False,channels={})
        def abstain(reason):
            self.history.clear()
            return dict(out,status=reason)
        if frame is None:
            return abstain('no_exposure')
        if point is None:
            return abstain('invalid_position')
        lag = frame['t']-stamp
        if not 0<=lag<=model.MAX_AGE:
            return abstain('camera_gap')
        if rays is None:
            return abstain('no_direction')
        # Deliberately use the full set of directions and both runways. Never
        # choose the strip, width or a candidate using the submitted report.
        b = model.solve(self.eye,rays[None],np.ones((1,len(rays)),bool),[self.width])
        if not b.count.item():
            return abstain('no_finite_runway_interval')
        lo,hi = model.compare(b,np.asarray(point).reshape(1,1,3),self.eye,[lag],self.rule)
        self.history.append((stamp,lo.reshape(2),hi.reshape(2)))
        t,lower,upper = zip(*self.history)
        hits = model.first_signed(t,np.array(lower),np.array(upper))
        for j,k in enumerate(model.CHANNELS):
            l,h = float(lower[-1][j]),float(upper[-1][j])
            sign = int(l>0.)-int(h<0.)
            out['channels'][k] = dict(optical_m=[float(b.lower[0,0,j]),float(b.upper[0,0,j])],
                                      difference_m=[l,h],sign=sign,
                                      persistent_sign=sign if hits[j]>=0 else 0)
        return dict(out,status='conditional',ray_strip_pairs=int(b.count.item()))


def stream(events,queue,target,width,rule):
    if queue.pending or queue.feed.stamps or queue.closed:
        raise ValueError('expected unused arrival queue')
    monitor = Monitor(target,width,rule)
    feed = queue.feed = Positions(target)
    for frame in queue.frames(events):
        rays = monitor.observe(frame)
        while feed.new:
            stamp,point = feed.new.popleft()
            yield monitor.emit(stamp,point,frame,rays)
    for stamp,point in feed.new:
        yield monitor.emit(stamp,point)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed arrival events or stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--assume-half-width-m',type=int,required=True,choices=model.WIDTHS,
                   help='assume target above 07L or 07R within this lateral limit')
    p.add_argument('--rule',required=True,choices=model.RULES)
    p.add_argument('--hold-ms',type=int,default=250)
    a = p.parse_args()
    q = ArrivalQueue(a.hold_ms/1000.)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as src:
        for row in stream(lines(src),q,a.id,a.assume_half_width_m,a.rule):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(q.counts),sort_keys=True),file=sys.stderr)
