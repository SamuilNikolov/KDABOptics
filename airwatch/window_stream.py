"""Clock-window comparison of a local JSONL report stream and fixed-camera directions."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from . import clock_window as model
from .arrival import ArrivalQueue,lines
from .integrity import Feed


class Positions(Feed):
    """Retain just the selected packet times and positions until camera release."""
    def __init__(self,target):
        super().__init__(bounded=True)
        self.target = target
        self.new = deque()

    def add(self,row):
        super().add(row)
        if row['id']==self.target:
            if len(self.new)>=512:
                raise ValueError('too many reports before camera release')
            self.new.append((row['t'],self.points[self.target][-1]))


class Monitor:
    def __init__(self,target,tolerance):
        self.target = target
        self.tolerance = tolerance
        self.history = deque(maxlen=3)

    def emit(self,stamp,delivery,status,values=None,observed=0):
        row = dict(id=self.target,t=stamp,tolerance_m=self.tolerance,status=status,
                   decision_s=delivery.get('decision_s'),simulated_flush=delivery.get('simulated_flush',False),
                   observed_frames=observed,methods={})
        if values is None:
            self.history.clear()
            return row
        low = np.maximum(0.,np.array([values[k].item() for k in model.METHODS])-self.tolerance)
        self.history.append((stamp,low>0.))
        times,positive = zip(*self.history)
        votes = model.triples(times,np.stack(positive,axis=1))[:,-1]
        for k,x,flag in zip(model.METHODS,low,votes,strict=True):
            if not np.isfinite(x):
                entry = dict(status='insufficient_frames',lower_m=None)
            else:
                label = 'conditional_discrepancy' if flag else 'accumulating' if x>0. else 'inconclusive'
                entry = dict(status=label,lower_m=float(x))
            row['methods'][k] = entry
        return row


def stream(events,queue,target,tolerance=18):
    """Defer all comparisons (even Single) until the end of the admissible clock window."""
    if (not isinstance(target,str) or not 0<len(target)<=80 or tolerance not in model.NOISE
            or queue.pending or queue.feed.stamps or queue.closed):
        raise ValueError('expected target, tolerance and unused arrival queue')
    feed = queue.feed = Positions(target)
    monitor = Monitor(target,tolerance)
    frames = deque()
    eye = epoch = None
    for frame in queue.frames(events):
        t,delivery = frame['t'],frame['delivery']
        obs = frame['observations']
        current = np.asarray(obs[0]['eye_enu'],float) if obs else None
        if obs:
            model.camera([frame],current)
        if frames and (epoch!=frame.get('epoch') or
                       eye is not None and current is not None and not np.array_equal(eye,current)):
            while feed.new and feed.new[0][0]<t:
                yield monitor.emit(feed.new.popleft()[0],delivery,'camera_change')
            monitor.history.clear()
            frames.clear()
            eye = None
        epoch = frame.get('epoch')
        if current is not None:
            eye = current
        frames.append(dict(t=t,observations=obs))
        while feed.new and feed.new[0][0]+model.CLOCK<=t:
            stamp,point = feed.new.popleft()
            if point is None:
                yield monitor.emit(stamp,delivery,'invalid_position')
            elif t-stamp-model.CLOCK>model.MAX_AGE+1.e-8:
                yield monitor.emit(stamp,delivery,'camera_gap')
            elif eye is None or not any(f['observations'] and stamp-model.CLOCK<=f['t']<=stamp+model.CLOCK
                                        for f in frames):
                yield monitor.emit(stamp,delivery,'no_direction')
            else:
                w,values = model.infer([stamp],np.asarray(point).reshape(1,1,3),eye,frames)
                yield monitor.emit(stamp,delivery,'evaluated',values,int(w.valid.sum()))
        while frames and frames[0]['t']<t-model.CLOCK*2-1.e-8:
            frames.popleft()
        if len(frames)>256:
            raise ValueError('unsupported camera rate')
    for stamp,_ in feed.new:
        yield monitor.emit(stamp,{},'end_of_recording' if frames else 'no_exposure')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='arrival-ordered JSONL, default stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    p.add_argument('--tolerance-m',type=int,choices=model.NOISE,default=18)
    a = p.parse_args()
    queue = ArrivalQueue(a.hold_ms/1000.)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as src:
        for row in stream(lines(src),queue,a.id,a.tolerance_m):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
