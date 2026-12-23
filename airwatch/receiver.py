"""One optical integrity stream with independent source health and bounded blackout recovery."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .arrival import lines
from .integrity import MAX_AGE
from .rate_stream import velocity
from .source_health import Updates,Watch
from .unified_stream import Unified,record


class Packets(Updates):
    def __init__(self,target):
        super().__init__(target)
        self.new = deque()

    def add(self,row):
        super().add(row)
        if row['id']==self.target:
            if len(self.new)>=512:
                raise ValueError('expected the configured 5 Hz target rate')
            self.new.append((row['t'],self.points[self.target][-1],velocity(row)))


class Receiver(Watch):
    """Bound each camera session separately. Do not carry optical links over a timeout."""
    def __init__(self,target,hold_s=.25):
        super().__init__(target,hold_s)
        self.feed = Packets(target)
        self.index = self.session = 0
        self.tracker = self.previous_frame = None

    def close_session(self,reason):
        if self.tracker is None:
            return
        out = dict(record(self.feed.target),decision_s=self.last,epoch=self.tracker.epoch,
                   kind='session_end',reason=reason,session=self.session,unfinished=[])
        self.tracker.finish(reason,out)
        self.tracker = self.previous_frame = None
        yield out

    def remove_unmatched(self,before=None):
        """Release missing exposures only after all timely matching frames are impossible."""
        q = self.feed.new
        while q and (before is None or q[0][0]+MAX_AGE+1.e-8<before):
            t,_,_ = q.popleft()
            self.counts['target_without_exposure'] += 1
            out = dict(record(self.feed.target),decision_s=self.last,kind='unobserved',
                       session=None,unfinished=[])
            for field in ('reports','velocity','height'):
                out[field].append(dict(id=self.feed.target,t=t,decision_s=self.last,epoch=None,
                                       status='no_exposure',support='none',link_sequence=None,simulated_flush=False))
            yield out

    def consume(self,frame):
        if self.tracker is not None:
            if frame.get('epoch')!=self.tracker.epoch:
                yield from self.close_session('epoch_change')
            elif frame['t']-self.previous_frame>=self.gaps['frame']-1.e-9:
                yield from self.close_session('camera_timeout')
        if self.tracker is None:
            yield from self.remove_unmatched(frame['t'])
            self.session += 1
            self.tracker = Unified(self.feed.target,frame.get('epoch'))
        self.previous_frame = frame['t']
        row = dict(record(self.feed.target,frame),kind='exposure',session=self.session,unfinished=[])
        self.tracker.frame(frame,self.feed,self.index,row)
        self.index += 1
        yield row

    def run(self,events):
        if self.closed:
            raise ValueError('cannot resume a closed receiver')
        for event in events:
            for f in self.advance(event):
                yield from self.consume(f)
            if self.tracker is not None and self.last>=self.deadline(self.previous_frame)+self.gaps['frame']-1.e-9:
                yield from self.close_session('camera_timeout')
            if self.tracker is None:
                yield from self.remove_unmatched(self.last-self.hold)
            if event['kind']=='tick':
                row = self.snapshot()
                if row:
                    yield dict(row,kind='source_health',session=self.session if self.tracker else None)
        yield from self.close_session('end_of_recording')
        yield from self.remove_unmatched()
        self.closed = True
        yield dict(kind='closed',id=self.feed.target,decision_s=self.last if self.started is not None else None,
                   counts=dict(self.counts),sessions=self.session,pending=len(self.pending),
                   pending_target=sum(key[1]==0 and key[2]==self.feed.target for key in self.pending))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--hold-ms',type=int,default=250)
    a = p.parse_args()
    receiver = Receiver(a.id,a.hold_ms/1000.)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as f:
        for row in receiver.run(lines(f)):
            print(json.dumps(row,allow_nan=False,separators=(',',':')),flush=True)
