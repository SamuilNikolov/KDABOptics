"""One-pass, bounded single-camera integrity replay on 5 Hz decoded local reports."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .clock_stream import Window
from .displacement import Offset
from .elevation_stream import CAPS, at_cap, solve
from .gap_evidence import Packet
from .integrity import Integrity
from .ramp_monitor import Monitor, METHODS as TREND_METHODS
from .rapid_scale import METHODS, project
from .rate_capture import Capture
from .rate_stream import RateFeed, Votes
from .step_stream import StepObserver
from .transverse_trend import interval


class Associations(Integrity):
    """Expose the same association decisions to immediate and delayed fits."""
    def step(self, t, observations, reports):
        self.checks = super().step(t, observations, reports)
        return self.checks


def contributors(history, count):
    """Summarize the report-to-track links, not the correctness of image labels."""
    if not 0<count<=len(history):
        raise ValueError('incomplete support history')
    rows = list(history)[-count:]
    unique = rows.count('unique')
    historical = rows.count('history_only')
    return dict(samples=count,unique=unique,history_only=historical,
                other=count-unique-historical)


def discrepancy(raw, obs):
    """Use report minus optical signs even for supplemental pose and span range."""
    out = {k:raw[k] for k in ('angle_deg','transverse_m','reported_range_m','report_right_m',
                               'report_up_m','model_match') if k in raw}
    out['visual_model'] = obs.get('visual_model')
    if 'range_m' in raw:
        metric = obs['metric']
        out['conditional'] = dict(method=metric.get('method'),optical_range_m=metric['range_m'],
            range_m=-raw['range_m'],east_m=-raw['east_m'],north_m=-raw['north_m'],
            ellipsoid_height_m=-raw['height_m'])
    pose = {k:(-raw[k]+180.)%360.-180. for k in ('heading_deg','pitch_deg','roll_deg') if k in raw}
    if pose:
        out['supplemental'] = pose
    return out


class Track:
    def __init__(self, target, epoch):
        self.target = target
        self.epoch = epoch
        self.capture = Capture(5,target,(1.,2.))
        self.capture.links = Associations(5)
        self.trajectory = StepObserver(5,2.25)
        self.monitor = Monitor()
        self.vertical = Window(5,6.)
        self.velocity = Votes(5,1.,2.,extended=True)
        self.pending = {1.:{},2.:{}}
        self.link = None
        self.segment = 0
        self.last_stamp = -float('inf')
        self.support = deque(maxlen=320)
        self.vertical_links = deque(maxlen=192)
        self.rate_links = deque(maxlen=3)
        self.groups = {1.:None,2.:None}

    def position(self, packet, association, frame, index):
        stamp,point,_ = packet
        obs,check = association
        if point is None or check is None or check.get('packet_t')!=stamp:
            obs,check = None,None
        support = check['support'] if check else 'none'
        if point is None:
            self.trajectory.link = None
        if support=='competing':
            obs = None
        if obs is None:
            self.link = None
        else:
            link = self.capture.links.links[obs['track']]
            if link is not self.link or stamp-self.last_stamp>.3+1.e-7:
                self.link = link
                self.segment += 1
            # The step replay permits a missing report inside its separate
            # trajectory budget. Its historical bearing check owns its gap rule.
            if link is not self.trajectory.link:
                self.trajectory.link = link
                self.trajectory.epoch += 1
                self.trajectory.offset = Offset(report_hz=5)
        segment = self.segment if obs is not None else None
        self.last_stamp = stamp
        self.support.append(support)
        p = Packet(stamp,frame['t'],point,index,obs,segment)
        stamp_result = self.trajectory.advance(Packet(stamp,frame['t'],point,index,obs,
            self.trajectory.epoch if obs is not None else None))
        result = self.monitor.push(p)
        regions = {k:project(p,result['mean'] if result else None,k) for k in METHODS}
        row = dict(t=stamp,track=obs['track'] if obs else None,link_sequence=segment,
                   support=support,trajectory=stamp_result,regions=regions,trends=[])
        if check and obs:
            row['angular_status'] = check['status']
            row['residual'] = discrepancy(check['residual'],obs)
        if result:
            row['mean_links'] = contributors(self.support,result['mean']['geometry']['samples'])
            for seconds,trend in result['trends'].items():
                fit = trend['fit']
                row['trends'].append(dict(window_s=seconds,rate_mps=fit['rate_mps'],
                    links=contributors(self.support,fit['samples']),
                    step_nominal=interval(fit,clock='step'),
                    persistent={k:trend['alerts']['step',k] for k in TREND_METHODS}))
        return row

    def consume(self, results, output):
        for t,w,result in results:
            self.pending[w][t]['fit'] = result
        for w,records in self.pending.items():
            while records:
                t = next(iter(records))
                if 'fit' not in records[t]:
                    break
                item = records.pop(t)
                packet,r = item['packet'],item['fit']
                seq = item['link_sequence']
                meta = dict(t=t,id=self.target,link_sequence=seq,support=item['support'],epoch=self.epoch,
                            decision_s=output['decision_s'],simulated_flush=output['simulated_flush'])
                if self.groups[w]!=seq:
                    self.groups[w] = seq
                    if w==1.:
                        self.velocity = Votes(5,1.,2.,extended=True)
                        self.rate_links.clear()
                    else:
                        self.vertical = Window(5,6.)
                        self.vertical_links.clear()
                if w==1.:
                    self.rate_links.append(item['support'])
                    comparison = self.velocity.emit(self.target,packet,r,output['decision_s'])
                    if comparison['reported']['status'] in ('discrepancy','below_threshold'):
                        comparison['vote_links'] = contributors(self.rate_links,3)
                    output['velocity'].append(dict(comparison,**meta))
                else:
                    self.vertical_links.append(item['support'])
                    row = self.vertical.push(t,packet[1],r)
                    if row['status']=='ready':
                        fit = solve(self.vertical)
                        row.update(fit,bound_s=.25,report_sigma_m=3.,
                                   links=contributors(self.vertical_links,row['samples']))
                        if fit['status']=='estimated':
                            row['conditional'] = [at_cap(fit,d) for d in CAPS]
                    output['height'].append(dict(row,**meta))

    def frame(self, frame, feed, index, out):
        t = frame['t']
        fresh = []
        while feed.new:
            packet = feed.new.popleft()
            if packet[0]>t or len(fresh)+max(map(len,self.pending.values()))>=1024:
                raise ValueError('out-of-order or excessive target reports')
            fresh.append(packet)
        tokens = [(s,s,p) for s,p,v in fresh]
        fits = list(self.capture.step(frame,feed.snapshot(t),tokens))
        links = self.capture.links
        match = next(((o,r) for o,r in zip(frame['observations'],links.checks,strict=True)
                      if r['report_id']==self.target),(None,None))
        out.update(health=feed.health(t,[self.target],links.gap)[self.target],
                   link=match[1]['status'] if match[1] else 'no_lock')
        if out['link'] in ('ambiguous','report_gap'):
            self.trajectory.link = None
        for packet in fresh:
            row = self.position(packet,match,frame,index)
            out['reports'].append(row)
            for records in self.pending.values():
                records[packet[0]] = dict(packet=packet,link_sequence=row['link_sequence'],support=row['support'])
        self.consume(fits,out)

    def finish(self, reason, out):
        self.consume(self.capture.clear(reason),out)
        if any(self.pending.values()):
            raise RuntimeError('unaccounted target reports')


def record(target,frame=None):
    delivery = frame['delivery'] if frame else {}
    return dict(id=target, t=frame['t'] if frame else None, epoch=frame.get('epoch') if frame else None,
                decision_s=delivery.get('decision_s'),simulated_flush=delivery.get('simulated_flush',False),
                reports=[],velocity=[],height=[])


def stream(events, queue, target):
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending or queue.feed.stamps
            or queue.closed):
        raise ValueError('expected target ID and a fresh queue')
    feed = queue.feed = RateFeed(target)
    track = None
    for i,frame in enumerate(queue.frames(events)):
        out = record(target,frame)
        if track is None or frame.get('epoch')!=track.epoch:
            if track is not None:
                track.finish('epoch_change',out)
            track = Track(target,frame.get('epoch'))
        track.frame(frame,feed,i,out)
        yield out
    out = record(target)
    if track is not None:
        track.finish('end_of_recording',out)
    while feed.new:
        stamp,_,_ = feed.new.popleft()
        queue.counts['target_without_exposure'] += 1
        for key in ('reports','velocity','height'):
            out[key].append(dict(t=stamp,id=target,status='no_exposure',support='none',link_sequence=None,
                                 decision_s=None,epoch=None,simulated_flush=False))
    if any(out[k] for k in ('reports','velocity','height')):
        yield dict(out,health='end_of_recording',link='no_exposure')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,help='mixed arrival JSONL, otherwise stdin')
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    args = p.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)


if __name__=='__main__':
    main()
