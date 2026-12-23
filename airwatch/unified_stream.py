"""One local 5 Hz target stream with shared camera association and fixed-lag evidence."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import ArrivalQueue,lines
from .change_stream import Reporter
from .chord_velocity import Observer as Chords,POINTS,INTERVALS
from .gap_evidence import Packet
from .rate_stream import RateFeed
from .track_stream import Track,contributors,record


class Unified(Track):
    def __init__(self,target,epoch):
        super().__init__(target,epoch)
        self.changes = Reporter()
        self.chords = Chords()
        self.chord_support = deque(maxlen=max(INTERVALS)+1)

    def position(self,packet,association,frame,index):
        row = super().position(packet,association,frame,index)
        stamp,point,_ = packet
        obs = association[0] if row['link_sequence'] is not None else None
        # Level and change windows require the same uninterrupted segment.
        # A retained trajectory may span several such segments after a miss.
        measurement = Packet(stamp,frame['t'],point,index,obs,row['link_sequence'])
        changes = self.changes.push(measurement,row['support'])
        changes['link_epoch'] = self.trajectory.epoch if obs is not None else None
        if changes.pop('peak')!=row['regions']['peak']:
            raise ValueError('position and change evidence have different support')
        row['changes'] = changes
        return row

    def consume(self,results,output):
        # The centered rate fits can finish out of order. Keep references to
        # pending items and process only those released by the ordered consumer.
        items = self.pending[1.].copy()
        before = len(output['velocity'])
        super().consume(results,output)
        for result in output['velocity'][before:]:
            item = items[result['t']]
            t,p,v = item['packet']
            a = self.chords.push(t,item['fit'],p,v,item['link_sequence'])
            self.chord_support.append(item['support'])
            rows = []
            for n,measures in a.items():
                values = {k:dict(right_mps=float(x[0]),up_mps=float(x[1]),
                                 magnitude_mps=float(np.linalg.norm(x)),profiled=k not in POINTS)
                          for k,x in measures.items()}
                rows.append(dict(start_s=self.chords.q[-n-1][0],end_s=t,intervals=n,
                                 support=contributors(self.chord_support,n+1),measures=values))
            result['chords'] = rows

    def finish(self,reason,out):
        super().finish(reason,out)
        out['unfinished'].extend(dict(a,epoch=self.epoch) for a in self.changes.finish(reason))


def stream(events,queue,target):
    if (not isinstance(target,str) or not 0<len(target)<=80 or queue.pending or queue.feed.stamps
            or queue.closed):
        raise ValueError('expected target ID and a fresh queue')
    feed = queue.feed = RateFeed(target)
    track = None
    for i,frame in enumerate(queue.frames(events)):
        out = dict(record(target,frame),unfinished=[])
        if track is None or frame.get('epoch')!=track.epoch:
            if track is not None:
                track.finish('epoch_change',out)
            track = Unified(target,frame.get('epoch'))
        track.frame(frame,feed,i,out)
        yield out
    out = dict(record(target),unfinished=[])
    if track is not None:
        track.finish('end_of_recording',out)
    while feed.new:
        stamp,_,_ = feed.new.popleft()
        queue.counts['target_without_exposure'] += 1
        for key in ('reports','velocity','height'):
            out[key].append(dict(t=stamp,id=target,status='no_exposure',support='none',link_sequence=None,
                                 decision_s=None,epoch=None,simulated_flush=False))
    if any(out[k] for k in ('reports','velocity','height','unfinished')):
        yield dict(out,health='end_of_recording',link='no_exposure')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    a = p.parse_args()
    q = ArrivalQueue(a.hold_ms/1000.)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as src:
        for result in stream(lines(src),q,a.id):
            print(json.dumps(result,allow_nan=False,separators=(',',':')),flush=True)
    print(json.dumps(dict(q.counts),sort_keys=True),file=sys.stderr)
