"""Observe receiver ticks independently of imagery and report association."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .arrival import ArrivalQueue,lines,seconds
from .integrity import Feed


class Updates(Feed):
    def __init__(self,target):
        super().__init__(bounded=True)
        self.target = target
        self.conflicts = set()
        self.latest = None
        self.released = Counter()

    def add(self,row):
        super().add(row)
        if row['id']!=self.target:
            return
        t = row['t']
        if t in self.conflicts:
            self.conflicts.remove(t)
            label = 'conflict'
        else:
            label = 'available' if row.get('position_valid',True) else 'no_fix'
        self.latest = (t,label)
        self.released[label] += 1


class Watch(ArrivalQueue):
    """Health of the chosen report ID and the camera input, before association.

    A receiver tick closes event-time deadlines. A late or duplicate packet
    is still traffic but must not make the measurement look current.
    """
    def __init__(self,target,hold_s=.25,report_gap=.75,camera_gap=.25):
        super().__init__(hold_s)
        if not isinstance(target,str) or not 0<len(target)<=80:
            raise ValueError('expected target ID')
        self.gaps = dict(report=seconds(report_gap),frame=seconds(camera_gap))
        if min(self.gaps.values())<=0.:
            raise ValueError('expected positive freshness limits')
        self.feed = Updates(target)
        self.started = None
        self.raw = {}
        self.frame = None
        self.rejected = Counter()
        self.previous = None

    def add(self,kind,data,arrival):
        before = self.counts.copy()
        super().add(kind,data,arrival)
        if kind=='report' and data.get('id')!=self.feed.target:
            return
        self.raw[kind] = arrival
        for key,value in (self.counts-before).items():
            if key.endswith(('_late','_duplicate','_future','_conflict')):
                self.rejected[key] += value
                if key=='report_conflict':
                    self.feed.conflicts.add(data['t'])

    def status(self,kind,item,now):
        gap = self.gaps[kind]
        arrival = self.raw.get(kind)
        stamp = item[0] if item else None
        state = None
        if item and now<self.deadline(stamp)+gap-1.e-9:
            state = item[1]
        elif item is None and now<self.started+self.hold+gap-1.e-9:
            state = 'awaiting'
        elif arrival is not None and now<arrival+gap-1.e-9:
            state = 'traffic_without_fresh_data'
        else:
            state = 'silent'
        return dict(state=state,latest_t=stamp,last_arrival_s=arrival)

    def advance(self,e):
        """Consume a single arrival and yield each exposure at its release time."""
        if self.closed:
            raise ValueError('cannot reuse a watch')
        now = seconds(e['arrival_s'])
        if self.started is None:
            self.started = now
        if now<self.last:
            raise ValueError('arrival times must be nondecreasing')
        self.last = now
        tick = e['kind']=='tick'
        if tick:
            self.tick = now
        for f in self.release(now,inclusive=tick):
            self.frame = (f['t'],'observations' if f['observations'] else 'empty')
            yield f
        if not tick:
            self.add(e['kind'],e['data'],now)

    def snapshot(self,all_ticks=False):
        report = self.status('report',self.feed.latest,self.last)
        camera = self.status('frame',self.frame,self.last)
        state = report['state'],camera['state']
        changed = state!=self.previous
        self.previous = state
        if all_ticks or changed:
            return dict(id=self.feed.target,decision_s=self.last,report=report,camera=camera,
                        target_released=dict(self.feed.released),frames_released=self.counts['frames_released'],
                        delivery=dict(self.rejected))

    def follow(self,events,all_ticks=False):
        """Output on real input ticks only. Do not invent future receiver time at EOF."""
        if self.closed:
            raise ValueError('cannot reuse a watch')
        for e in events:
            for _ in self.advance(e):
                pass
            if e['kind']=='tick':
                row = self.snapshot(all_ticks)
                if row:
                    yield row
        self.closed = True


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id',required=True)
    parser.add_argument('--events',type=Path)
    parser.add_argument('--all-ticks',action='store_true')
    parser.add_argument('--hold-ms',type=int,default=250)
    parser.add_argument('--report-gap-ms',type=int,default=750)
    parser.add_argument('--camera-gap-ms',type=int,default=250)
    args = parser.parse_args()
    q = Watch(args.id,args.hold_ms/1000.,args.report_gap_ms/1000.,args.camera_gap_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as events:
        for r in q.follow(lines(events),args.all_ticks):
            print(json.dumps(r,allow_nan=False,separators=(',',':')),flush=True)
