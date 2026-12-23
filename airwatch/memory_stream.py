"""Stream experimental transverse intervals with explicit retained-link support."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue, lines
from .memory_scale import Monitor, METHODS, START, DELAY, project
from .step_stream import StepObserver, TargetFeed
from .track_stream import Associations, contributors


class Observer(StepObserver):
    def __init__(self,target):
        super().__init__(5,2.25)
        self.target = target
        self.links = Associations(5)
        self.scales = Monitor()
        self.support = deque(maxlen=128)
        self.last_unique = None

    def advance(self,packet):
        item = super().advance(packet)
        match = next((a for a in self.links.checks if a['report_id']==self.target
                      and a.get('packet_t')==packet.stamp),None)
        status = match['support'] if match is not None else 'none'
        result = self.scales.push(packet)
        q = self.scales.rapid.geometry.q
        if len(q)<=1:
            self.support.clear()
            self.last_unique = None
        if q:
            self.support.append(status)
            if status=='unique':
                self.last_unique = packet.stamp
        item.update(support=status,link_epoch=packet.epoch,
                    since_unique_s=None if self.last_unique is None else packet.stamp-self.last_unique,
                    regions={m:project(packet,result,m) for m in METHODS})
        if result is not None:
            item['mean_links'] = contributors(self.support,result['geometry']['samples'])
            if result['memory_ratio'] is not None:
                item['calibration_links'] = contributors(list(self.support)[:-DELAY],START+1-DELAY)
        return item


def stream(events,queue,target):
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending
            or queue.feed.stamps or queue.closed):
        raise ValueError('expected target ID and a fresh arrival queue')
    feed = queue.feed = TargetFeed(target)
    epoch = observer = None
    for i,frame in enumerate(queue.frames(events)):
        if observer is None or epoch!=frame.get('epoch'):
            epoch = frame.get('epoch')
            observer = Observer(target)
        yield dict(observer.frame(frame,feed,i),camera_epoch=epoch)
    if feed.new:
        queue.counts['target_without_exposure'] += len(feed.new)
        yield dict(t=None,id=target,camera_epoch=epoch,decision_s=None,simulated_flush=False,
                   health='no_exposure',link='no_exposure',reports=[
                       dict(t=t,eligibility='no_exposure',support='none',link_epoch=None,
                            since_unique_s=None,regions={m:dict(status='no_exposure') for m in METHODS})
                       for t,_ in feed.new])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--id',required=True)
    parser.add_argument('--hold-ms',type=int,default=250)
    args = parser.parse_args()
    queue = ArrivalQueue(args.hold_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as source:
        for row in stream(lines(source),queue,args.id):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(queue.counts),sort_keys=True),file=sys.stderr)
