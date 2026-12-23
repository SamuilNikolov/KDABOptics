"""Conditional lag/displacement fit for a pre-associated stable segment."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from .epoch_shift import EpochStream
from .freshness import MAX_DELAY


class Segment:
    def __init__(self,track,budget=.6):
        if type(track) not in (int,str):
            raise ValueError('expected integer or string track')
        self.track = track
        self.budget = budget
        self.samples = deque(maxlen=48)
        self.key = self.last = None

    def push(self,fix,camera,now):
        from .speed_profile import observe,profile
        stamp = fix.t
        row = dict(t=stamp,arrival_s=fix.arrival,decision_s=now,alert=False,profile=None)
        span = camera.window(stamp,stamp)
        if not fix.point or not fix.speed or now-stamp>MAX_DELAY or fix.uncertainty>2.:
            self.samples.clear()
            return dict(row,status='no_fix')
        if not span or self.track not in span[0][3]:
            self.samples.clear()
            return dict(row,status='missing_track')
        exposure,_,epoch,obs = span[0]
        axes = obs[self.track]
        key = self.track,epoch,axes[0]
        sample = observe(fix,axes,exposure)
        if not sample:
            self.samples.clear()
            return dict(row,status='weak_geometry')
        if self.samples:
            f,t = self.last
            if fix.point==f.point:
                return dict(row,status='unchanged_fix')
            if (key!=self.key or stamp-f.t>3.25 or
                    not camera.continuous(key,t,exposure)):
                self.samples.clear()
        self.last,self.key = (fix,exposure),key
        self.samples.append(sample)
        result = profile(self.samples,self.budget,drift=True)
        status = 'collecting' if result is None else 'evaluated'
        return dict(row,status=status,profile=result)


def reader(target,track,budget=.6):
    s = EpochStream(target)
    s.monitor = Segment(track,budget)
    return s


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id',required=True)
    p.add_argument('--track',required=True,type=json.loads,help='JSON number or quoted string')
    p.add_argument('--events',type=Path)
    p.add_argument('--clock-step-ms',type=float,default=600.)
    args = p.parse_args()
    s = reader(args.id,args.track,args.clock_step_ms/1000.)
    with args.events.open(encoding='utf-8-sig') if args.events else sys.stdin as src:
        for row in s.run(lines(src)):
            print(json.dumps(row,allow_nan=False),flush=True)
