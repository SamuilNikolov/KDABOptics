"""Local mixed JSONL velocity comparison. Emit one decision per released target report."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys

import numpy as np

from sitegeo import basis
from .arrival import ArrivalQueue,lines
from .bearing_rate import WINDOWS,compare
from .integrity import Feed
from .rate_capture import Capture
from .rate_trial import SCALES,THRESHOLDS


def velocity(row):
    """KDAB tangent coordinates or speed and true ground track at the aircraft."""
    if not row.get('position_valid',True):
        return None
    vector = row.get('velocity_enu_mps')
    if vector is not None:
        if (not isinstance(vector,list) or len(vector)!=3 or
                any(type(v) not in (int,float) or not math.isfinite(v) for v in vector)):
            raise ValueError('expected a finite KDAB ENU velocity triple')
        if row.get('track_deg') is not None:
            raise ValueError('choose one velocity representation')
        return np.array(vector,float)
    fields = ('ground_speed_mps','track_deg','vertical_speed_mps')
    if any(row.get(k) is None for k in fields):
        return None
    speed,angle,climb = (row[k] for k in fields)
    if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (speed,angle,climb))
            or speed<0 or not 0<=angle<360):
        raise ValueError('expected speed, true track in [0,360) and climb')
    lon,lat = np.radians([row['lon'],row['lat']])
    east = np.array([-np.sin(lon),np.cos(lon),0.])
    up = np.array([np.cos(lon)*np.cos(lat),np.sin(lon)*np.cos(lat),np.sin(lat)])
    north = np.cross(up,east)
    a = np.radians(angle)
    return basis@(speed*(east*np.sin(a)+north*np.cos(a))+up*climb)


class RateFeed(Feed):
    """Retain target packets until the next exposure, including explicit invalid fixes."""
    def __init__(self,target):
        super().__init__(bounded=True)
        self.target = target
        self.new = deque()

    def add(self,row):
        super().add(row)
        if row['id']==self.target:
            if len(self.new)>=512:
                raise ValueError('too many reports without a camera exposure')
            self.new.append((row['t'],self.points[self.target][-1],velocity(row)))


class Votes:
    def __init__(self,hz,window,threshold,*,extended=False):
        if window not in WINDOWS or threshold not in THRESHOLDS:
            raise ValueError('unknown window or threshold')
        self.last = -math.inf
        self.track = None
        self.window = window
        self.threshold = threshold
        self.gap = 1.5/hz
        self.values = {k:deque(maxlen=3) for k in SCALES}
        self.extra = None
        if extended:
            from .scale_velocity import Votes as DistanceVotes
            self.extra = DistanceVotes(hz)

    def emit(self,target,packet,estimate,when):
        t,p,v = packet
        status = estimate['status']
        track = estimate.get('track')
        result = dict(id=target,t=t,decision_s=when,window_s=self.window,
                      threshold_mps=self.threshold,track=track)
        check = {}
        if status=='estimated':
            if v is None:
                status = 'velocity_missing'
            else:
                check = compare(estimate,p,v,estimate.get('span_m'))
                status = check['status']
        for scale,key in [('reported','at_report_range_mps'),('span','span_delta_mps')]:
            series = self.values[scale]
            if track!=self.track or t-self.last>self.gap or key not in check:
                series.clear()
            if key not in check:
                result[scale] = dict(status='no_scale' if status=='estimated' else status)
                continue
            series.append(check[key])
            entry = dict(status='accumulating',right_mps=check[key][0],up_mps=check[key][1])
            if len(series)==3:
                mean = np.mean(series,axis=0)
                score = float(np.linalg.norm(mean))
                entry.update(status='discrepancy' if score>=self.threshold else 'below_threshold',
                             mean_right_mps=float(mean[0]),mean_up_mps=float(mean[1]),score_mps=score)
            result[scale] = entry
        if self.extra is not None:
            from .scale_velocity import SCALES as methods,POINTS
            comparisons = self.extra.push(t,estimate,p,v)
            for k in methods:
                if k in SCALES:
                    continue
                if k not in comparisons:
                    result[k] = dict(status='no_scale' if status=='estimated' else status)
                    continue
                delta,score = comparisons[k]
                entry = dict(status='accumulating',right_mps=float(delta[0]),up_mps=float(delta[1]),
                             profiled=k not in POINTS)
                if score is not None:
                    entry.update(status='discrepancy' if score>=self.threshold else 'below_threshold',
                                 score_mps=score)
                result[k] = entry
            flags = [result[k]['status'] for k in ('reported','span')]
            ready = all(f in ('discrepancy','below_threshold') for f in flags)
            result['scale_conflict'] = flags[0]!=flags[1] if ready else None
        self.last,self.track = t,track
        return dict(result,status=status,rate_delta_mrad_s=check.get('rate_delta_mrad_s'))


def stream(events,queue,target,hz=5,window=1.,threshold=2.,*,extended=False):
    """Lazy consumption preserves bounded feed history and actual receiver release times."""
    if not target or len(target)>80 or queue.pending or queue.feed.stamps or queue.closed:
        raise ValueError('expected a target ID and fresh arrival queue')
    feed = queue.feed = RateFeed(target)
    pending = {}
    def record(results):
        for stamp,_,r in results:
            pending[stamp][1] = r
    def emit(when,simulated=False):
        while pending:
            key = next(iter(pending))
            packet,r = pending[key]
            if r is None:
                break
            del pending[key]
            yield dict(votes.emit(target,packet,r,when),simulated_flush=simulated)
    epoch = None
    engine = Capture(hz,target,(window,))
    votes = Votes(hz,window,threshold,extended=extended)
    for frame in queue.frames(events):
        t = frame['t']
        when = frame['delivery']['decision_s']
        simulated = frame['delivery']['simulated_flush']
        if epoch!=frame.get('epoch'):
            record(engine.clear('epoch_change'))
            yield from emit(when,simulated)
            engine = Capture(hz,target,(window,))
            votes = Votes(hz,window,threshold,extended=extended)
            epoch = frame.get('epoch')
        fresh = []
        while feed.new:
            packet = feed.new.popleft()
            stamp,point,_ = packet
            if stamp>t or len(pending)>=1024:
                raise ValueError('out-of-order or excessive target reports')
            pending[stamp] = [packet,None]
            fresh.append((stamp,stamp,point))
        record(engine.step(frame,feed.snapshot(t),fresh))
        yield from emit(when,simulated)
    record(engine.clear('end_of_recording'))
    yield from emit(None)
    for packet in feed.new:
        yield dict(votes.emit(target,packet,dict(status='no_exposure'),None),simulated_flush=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed arrival events or stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    p.add_argument('--hold-ms',type=int,default=250)
    p.add_argument('--window',type=float,choices=WINDOWS,default=1.)
    p.add_argument('--threshold',type=float,choices=THRESHOLDS,default=2.)
    p.add_argument('--compare-scales',action='store_true',help='include four additional distance checks')
    args = p.parse_args()
    q = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),q,args.id,args.report_hz,args.window,args.threshold,
                          extended=args.compare_scales):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(q.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
