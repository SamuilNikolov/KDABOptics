"""Attach a signed transverse uncertainty region to the local trajectory replay."""
import argparse
import json
import math
from pathlib import Path
import sys

from .arrival import ArrivalQueue,lines
from .prior_scatter import PriorScatter
from .residual_scale import ResidualScale
from .step_stream import StepObserver,TargetFeed
from .transverse_region import Envelope,region

METHODS = ('nominal','roughness','residual','minimum')


class RollingRegion:
    """One target. A lost link never transfers calibration or votes to a fresh one."""
    def __init__(self,hz=5,method='nominal',multiplier=4.,bound=.25):
        if method not in METHODS or not 0.<multiplier<math.inf:
            raise ValueError('expected supported scale and positive radius multiplier')
        self.hz,self.method,self.multiplier = hz,method,multiplier
        self.envelope = Envelope(hz,bound=bound)
        self.reset()

    def reset(self):
        self.prior = PriorScatter(self.hz)
        self.residual = ResidualScale(self.hz)
        self.streak = 0

    def push(self,packet):
        row = self.envelope.push(packet,self.multiplier)
        if len(self.envelope.q)<=1:
            self.reset()
        obs = packet.observation
        if packet.point is None:
            return dict(status='invalid_position')
        if obs is None:
            return dict(status='no_bearing')
        if not self.envelope.q:
            return dict(status='outside_geometry')
        a,b = self.prior.push(packet),self.residual.push(packet)
        if row is None:
            self.streak = 0
            return dict(status='warming_up',track=obs['track'])
        scale = dict(nominal=1.,roughness=a,residual=b,
                     minimum=min(a,b) if a is not None and b is not None else None)[self.method]
        # Keep the nominal geometry available during calibration warmup,
        # but withhold the selected method's response until it is ready.
        if scale is None:
            self.streak = 0
            return dict(status='calibrating',method=self.method,track=obs['track'],
                        nominal_center_m=row['center_m'],samples=row['samples'])
        if scale!=1.:
            row.update(region(row['center_m'],row['velocity_mps'],row['bound_s'],
                              row['scale_m']*scale,self.multiplier))
        self.streak = self.streak+1 if row['lower_m']>0. else 0
        # The enclosing frame carries decision time at the consumer.
        exposure = row.pop('decision_s')
        return dict(row,exposure_s=exposure,method=self.method,inflation=scale,
                    multiplier=self.multiplier,track=obs['track'],epoch=packet.epoch,
                    status='measured',persistent=self.streak>=2)


class Observer(StepObserver):
    def __init__(self,hz,budget,method,multiplier,bound):
        super().__init__(hz,budget)
        self.regions = RollingRegion(hz,method,multiplier,bound)

    def advance(self,p):
        return dict(super().advance(p),region=self.regions.push(p))


def stream(events,queue,target,hz=5,budget=2.25,method='nominal',multiplier=4.,bound=.25):
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending
            or queue.feed.stamps or queue.closed):
        raise ValueError('expected a target ID and fresh arrival queue')
    feed = queue.feed = TargetFeed(target)
    observer = Observer(hz,budget,method,multiplier,bound)
    epoch = None
    for i,frame in enumerate(queue.frames(events)):
        if epoch!=frame.get('epoch'):
            epoch = frame.get('epoch')
            observer = Observer(hz,budget,method,multiplier,bound)
        yield dict(observer.frame(frame,feed,i),camera_epoch=epoch)
    if feed.new:
        queue.counts['target_without_exposure'] += len(feed.new)
        yield dict(t=None,id=target,decision_s=None,simulated_flush=False,health='no_exposure',
                   camera_epoch=epoch,link='no_exposure',reports=[
                       dict(t=t,eligibility='no_exposure',region=dict(status='no_exposure'))
                       for t,_ in feed.new])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed arrival JSONL or stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    p.add_argument('--hold-ms',type=int,default=250)
    p.add_argument('--gap-budget',type=float,choices=(1.5,2.25,3.25),default=2.25)
    p.add_argument('--method',choices=METHODS,default='nominal')
    p.add_argument('--multiplier',type=float,default=4.)
    p.add_argument('--bound',type=float,default=.25)
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id,args.report_hz,args.gap_budget,
                          args.method,args.multiplier,args.bound):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
