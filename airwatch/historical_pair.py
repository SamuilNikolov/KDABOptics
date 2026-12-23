"""Keep a provisional discrepancy on the same locked optical track during competition."""
from dataclasses import dataclass
import math

from .change_stream import Reporter
from .gap_evidence import Packet
from .integrity import Integrity
from .refit_stream import History
from .rolling_contrast import Companion


@dataclass(frozen=True)
class Linked:
    packet: Packet
    support: str
    left: int
    unique: int
    age: float | None
    competed: float | None


class Historical:
    """Only consume locked pairs already emitted by Integrity. Never modify its choice."""
    def __init__(self):
        self.epoch = 0
        self.lock = self.key = None
        self.last = -math.inf

    def push(self,frame,stamp,when,obs,point,lock,support):
        if not self.last<stamp<=when or not math.isfinite(when):
            raise ValueError('invalid measurement order')
        if obs is None or point is None or lock is None:
            self.last,self.lock = stamp,None
            return Linked(Packet(stamp,when,point,frame), 'none',frame,0,None,None)
        if support not in ('unique','history_only','competing') or not lock.locked:
            raise ValueError('requires an existing lock')
        key = obs['track'],tuple(obs['eye_enu']),lock.key
        if lock is not self.lock or self.key!=key or abs(stamp-self.last-.2)>.1000001:
            self.epoch += 1
            self.anchor = self.rival = None
            self.unique,self.left = 0,frame
        self.last,self.lock,self.key = stamp,lock,key
        if support=='unique':
            self.anchor = stamp
            self.unique += 1
        if support=='competing' and self.rival is None:
            self.rival = stamp
        age = None if self.anchor is None else stamp-self.anchor
        elapsed = None if self.rival is None else stamp-self.rival
        return Linked(Packet(stamp,when,point,frame,obs,self.epoch),support,self.left,self.unique,age,elapsed)


def samples(frames,feed,target='A'):
    controller = Integrity(5)
    history = Historical()
    stamps = feed.stamps.get(target,())
    cursor = 0
    for i,f in enumerate(frames):
        now = f['t']
        observations = f['observations']
        reports = feed.snapshot(now)
        checks = controller.step(now,observations,reports)
        locked = [(o,controller.links[o['track']],r['support']) for o,r in zip(observations,checks,strict=True)
                  if r['report_id']==target and 'residual' in r]
        if len(locked)>1:
            raise ValueError('multiple locked candidates')
        while cursor<len(stamps) and stamps[cursor]<=now:
            stamp = stamps[cursor]
            point = feed.points[target][cursor]
            cursor += 1
            paired = locked and reports.get(target,{}).get('t')==stamp
            o,link,support = locked[0] if paired else (None,None,'none')
            yield history.push(i,stamp,now,o,point,link,support)


def observe(frames,feed):
    reporter,comparison,history = Reporter(),Companion(),History()
    for link in samples(frames,feed):
        p = link.packet
        row = reporter.push(p,link.support)
        result = comparison.push(p,reporter,row['peak'],row)
        alert = result.get('methods',{}).get('robust45')
        fit = history.push(p,alert is not None)
        yield link,result['status']=='measured',alert,fit
