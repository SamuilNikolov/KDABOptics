"""Local fixed-lag timing comparison on a previously established single-camera link."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys

import numpy as np

from .arrival import ArrivalQueue,lines
from .bearing_rate import plane
from .clock_profile import profile
from .rate_capture import Capture
from .step_stream import TargetFeed


class Window:
    """Hold only consecutive successful camera fits for the same target and origin."""
    def __init__(self,hz=5,duration=6.):
        if (hz not in (1,2,5,10) or not 3.<=duration<=15.
                or duration*hz<11):
            raise ValueError('window needs at least twelve reports spanning three seconds')
        self.hz = hz
        self.duration = duration
        self.samples = deque(maxlen=192)
        self.last = -math.inf

    def push(self,t,point,estimate):
        if not math.isfinite(t) or t<=self.last:
            raise ValueError('expected increasing target timestamps')
        q = self.samples
        if t-self.last>1.5/self.hz or estimate['status']!='estimated':
            q.clear()
        self.last = t
        if estimate['status']!='estimated':
            return dict(status=estimate['status'])
        if t!=estimate['t'] or point is None:
            raise ValueError('mismatched packet and optical fit')
        track = estimate['track']
        eye = np.asarray(estimate['eye_enu'])
        if q and (q[-1][1]!=track or np.linalg.norm(q[0][2]-eye)>.01):
            q.clear()
        ray = np.asarray(estimate['ray_enu'])
        derivative = plane(ray).T@estimate['rate_rad_s']
        q.append((t,track,eye,ray,derivative,point-eye,estimate['first_s'],estimate['last_s']))
        # Retain the boundary sample within half a packet interval. Otherwise
        # a few ms of positive jitter can discard a complete baseline.
        tolerance = .5/self.hz+1.e-7
        while t-q[0][0]>self.duration+tolerance:
            q.popleft()
        span = t-q[0][0]
        ready = len(q)>=12 and span>=3. and span>=self.duration-tolerance
        return dict(status='ready' if ready else 'warming_up',track=track,
                    samples=len(q),duration_s=span,from_s=q[0][0],
                    first_exposure_s=q[0][6],last_exposure_s=q[-1][7])

    def solve(self,sigma,bound):
        t,_,_,r,v,p,_,_ = zip(*self.samples)
        return profile(t,r,v,p,sigma=sigma,bound=bound)


def released(events,queue,target,hz):
    """One result per released target report in timestamp order, including unfinished fits."""
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending or queue.feed.stamps
            or queue.closed):
        raise ValueError('expected a target ID and a new queue')
    feed = queue.feed = TargetFeed(target)
    engine = Capture(hz,target,(2.,))
    pending = {}
    epoch = None

    def emit(results,when,simulated):
        for key,_,fit in results:
            pending[key][1] = fit
        while pending:
            key = next(iter(pending))
            point,fit = pending[key]
            if fit is None:
                break
            del pending[key]
            yield key,point,fit,when,simulated,epoch

    for frame in queue.frames(events):
        t = frame['t']
        when = frame['delivery']['decision_s']
        simulated = frame['delivery']['simulated_flush']
        if epoch!=frame.get('epoch'):
            yield from emit(engine.clear('epoch_change'),when,simulated)
            epoch = frame.get('epoch')
            engine = Capture(hz,target,(2.,))
        fresh = []
        while feed.new:
            stamp,point = feed.new.popleft()
            if stamp>t or len(pending)>=1024:
                raise ValueError('out-of-order or excessive target reports')
            pending[stamp] = [point,None]
            fresh.append((stamp,stamp,point))
        yield from emit(engine.step(frame,feed.snapshot(t),fresh),when,simulated)
    yield from emit(engine.clear('end_of_recording'),None,False)
    for stamp,point in feed.new:
        yield stamp,point,dict(status='no_exposure'),None,False,epoch


def stream(events,queue,target,hz=5,duration=6.,sigma=3.,bound=.25):
    if not 0.<sigma<math.inf or not 0.<=bound<=1.:
        raise ValueError('invalid report uncertainty or timing allowance')
    window = Window(hz,duration)
    previous = None
    for stamp,point,estimate,when,simulated,epoch in released(events,queue,target,hz):
        if previous!=epoch:
            window = Window(hz,duration)
            previous = epoch
        row = dict(window.push(stamp,point,estimate),id=target,t=stamp,decision_s=when,
                   simulated_flush=simulated,epoch=epoch)
        if row['status']=='ready':
            fit = window.solve(sigma,bound)
            status = fit['status']
            row.update(status=status,report_sigma_m=sigma,bound_s=bound)
            if status in ('partial','conditional'):
                row.update(position_response=fit['position_score']>=4.,
                           position_score=fit['position_score'],scatter=fit['scatter'],
                           interval_s=fit['interval_s'],excludes_zero=fit['shift_excludes_zero'])
                if status=='conditional':
                    row.update(enu_m=fit['enu_m'],fixed_clock_sigma_m=fit['fixed_clock_sigma_m'],
                               timing_excursion_m=fit['timing_excursion_m'])
            elif status=='inconsistent':
                row['scatter'] = fit['scatter']
        yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path,help='mixed arrival JSONL, otherwise stdin')
    parser.add_argument('--id',required=True)
    parser.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    parser.add_argument('--hold-ms',type=int,default=250)
    parser.add_argument('--duration',type=float,default=6.)
    parser.add_argument('--sigma',type=float,default=3.)
    parser.add_argument('--bound',type=float,default=.25)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id,args.report_hz,args.duration,args.sigma,args.bound):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
