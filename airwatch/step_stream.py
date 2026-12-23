"""Read local arrival events and compare one reported trajectory to independent bearings."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue,lines
from .displacement import Offset
from .gap_evidence import Packet,GapScan,limits
from .integrity import Feed,Integrity
from .prior_scatter import PriorScatter,adjusted
from .transverse_guard import screen


class TargetFeed(Feed):
    """Buffer released target positions until the next frame, without velocity assumptions."""
    def __init__(self,target):
        super().__init__(bounded=True)
        self.target = target
        self.new = deque()

    def add(self,row):
        super().add(row)
        if row['id']==self.target:
            if len(self.new)>=512:
                raise ValueError('too many target reports without a frame')
            self.new.append((row['t'],self.points[self.target][-1]))


class StepObserver:
    """An ENU trajectory peak and optical support are distinct fields."""
    def __init__(self,hz,budget):
        if budget not in limits(hz):
            raise ValueError('unsupported gap budget')
        self.hz,self.budget = hz,budget
        self.scan = GapScan(hz,2)
        self.scatter = PriorScatter(hz)
        self.links = Integrity(hz)
        self.epoch = 0
        self.link = self.offset = None

    def advance(self,p):
        prior = self.scatter.push(p)
        event = self.scan.push(p)
        result = dict(t=p.stamp,eligibility='invalid_position' if p.point is None else 'insufficient_history')
        if p.observation is not None:
            result['bearing'] = self.offset.step(p.stamp,p.observation,p.point,fit=False)
        if not event:
            return result
        if self.budget not in event['budgets']:
            return dict(result,eligibility='excess_gap')
        result['eligibility'] = 'tested'
        if not event['peak']:
            return result
        score = adjusted(event,prior)
        x,y,z = event['enu_m']
        result['peak'] = dict(last_before_s=event['last_before_s'],first_after_s=event['onset_s'],
                              east_m=x,north_m=y,up_m=z,magnitude_m=event['magnitude_m'],
                              min_after_timing_m=event['min_step_m'],implied_time_s=event['implied_time_s'],
                              raw_score=event['score'],guarded_score=event['time_score'],
                              guarded=event['time_guarded'],prior_scale=prior,adjusted_score=score,
                              adjusted=score>=5.,optical=event['visual'],
                              transverse_support=event['transverse_supported'],
                              screened_transverse=screen(event,prior))
        return result

    def frame(self,frame,feed,i):
        t,obs = frame['t'],frame['observations']
        target = feed.target
        reports = feed.snapshot(t)
        checks = self.links.step(t,obs,reports)
        candidate = None
        status = 'no_lock'
        for o,r in zip(obs,checks,strict=True):
            if r['report_id']!=target:
                continue
            status = r['status']
            if status in ('ambiguous','report_gap'):
                self.link = None
            elif 'residual' in r:
                candidate = o
        rows = []
        while feed.new:
            stamp,point = feed.new.popleft()
            if point is None:
                self.link = None
            hit = candidate if point is not None and reports.get(target,{}).get('t')==stamp else None
            if hit is not None:
                link = self.links.links[hit['track']]
                if link is not self.link:
                    self.epoch += 1
                    self.link = link
                    self.offset = Offset(report_hz=self.hz)
            packet = Packet(stamp,t,point,i,hit,self.epoch if hit is not None else None)
            rows.append(self.advance(packet))
        delivery = frame['delivery']
        return dict(t=t,id=target,decision_s=delivery['decision_s'],simulated_flush=delivery['simulated_flush'],
                    health=feed.health(t,[target],self.links.gap)[target],link=status,reports=rows)


def stream(events,queue,target,hz=5,budget=2.25):
    if not target or len(target)>80 or queue.pending or queue.feed.stamps or queue.closed:
        raise ValueError('expected a target ID and fresh arrival queue')
    feed = queue.feed = TargetFeed(target)
    observer = StepObserver(hz,budget)
    epoch = None
    for i,frame in enumerate(queue.frames(events)):
        if epoch!=frame.get('epoch'):
            epoch = frame.get('epoch')
            observer = StepObserver(hz,budget)
        yield observer.frame(frame,feed,i)
    if feed.new:
        queue.counts['target_without_exposure'] += len(feed.new)
        yield dict(t=None,id=target,decision_s=None,simulated_flush=False,health='no_exposure',
                   link='no_exposure',reports=[dict(t=t,eligibility='no_exposure') for t,_ in feed.new])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed JSONL file or stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--report-hz',type=int,choices=(1,2,5,10),default=5)
    p.add_argument('--gap-budget',type=float,choices=(1.5,2.25,3.25),default=2.25)
    p.add_argument('--hold-ms',type=int,default=250)
    args = p.parse_args()
    q = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),q,args.id,args.report_hz,args.gap_budget):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(q.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
