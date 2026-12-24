"""Replay one camera-supported episode and publish scheduled estimates without backdating."""
import argparse
import json
from pathlib import Path
import sys

from .arrival import lines,seconds
from .epoch_shift import EpochStream
from .position_stream import Adapter
from .revision_model import BANDS,POINTS,interval,load,tolerance
from .track_revision import TrackRevision,HORIZONS


class Review:
    def __init__(self,target,method='raw',spec=None):
        if method not in POINTS:
            raise ValueError('unknown point estimator')
        self.method = method
        self.spec = load() if spec is None else spec
        self.adapter = Adapter(target,'key_carry')
        self.reader = EpochStream(target)
        self.agent = self.reader.monitor = TrackRevision()
        self.index = 0

    def advance(self,now):
        # In a sparse recording, process due reports before the next event.
        # Results still carry the actual release time of the current input.
        while self.reader.pending:
            due = self.reader.pending[min(self.reader.pending)].due
            if due>=now:
                return
            for _ in self.reader.run([dict(kind='tick',arrival_s=due)]):
                pass

    def run(self,events):
        for event in events:
            now = seconds(event['arrival_s'])
            tick = event['kind']=='tick'
            self.advance(now)
            for _ in self.reader.run(self.adapter.run([event])):
                pass
            first = self.agent.initial
            if not first:
                continue
            while self.index<len(HORIZONS):
                h = HORIZONS[self.index]
                deadline = first['decision']+h
                if now<deadline or (now==deadline and not tick and h):
                    break
                update = self.agent.at(h)
                self.index += 1
                yield dict(id=self.reader.target,method=self.method,first_decision_s=first['decision'],
                           horizon_s=h,emitted_s=now,sample_available_s=update['available_s'],
                           samples=update['n'],initial_m=first['estimate'],
                           raw_clock_margin_ms=1000.*tolerance(first,update,self.spec),
                           intervals={b:interval(first,update,self.method,b,self.spec) for b in BANDS})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path)
    p.add_argument('--id',required=True)
    p.add_argument('--method',choices=POINTS,default='raw')
    a = p.parse_args()
    review = Review(a.id,a.method)
    with a.events.open(encoding='utf-8-sig') if a.events else sys.stdin as f:
        for item in review.run(lines(f)):
            print(json.dumps(item,allow_nan=False),flush=True)
    print(json.dumps(dict(outputs=review.index,matched=review.adapter.matcher.log)),file=sys.stderr)
