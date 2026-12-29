"""Choose an on-time landmark operating point on one recording, then freeze it."""
from collections import Counter
from dataclasses import dataclass
from math import isfinite

FLOORS=(0.,.35,.40,.45,.50,.55,.60,.65,.70,.75,.80,.85,1.)
COSTS=(0,1,3,6,10)


@dataclass(frozen=True)
class Review:
    block: int
    frame: int
    delivery: str
    result: str
    score: float | None

    def classify(self,floor):
        if (self.delivery not in ('late','ontime','skipped')
                or self.result not in ('correct','wrong','withheld','uncertain')
                or self.score is not None and (not isfinite(self.score) or self.score>=1.)
                or self.result in ('correct','wrong') and self.score is None
                or (self.delivery=='skipped' or self.result=='withheld') and self.score is not None):
            raise ValueError('invalid review')
        accepted=self.score is not None and self.score>=floor
        if self.result=='uncertain':
            return 'uncertain_issued' if self.delivery=='ontime' and accepted else 'uncertain_other'
        if self.delivery!='ontime':
            return self.delivery
        if self.score is None:
            return 'unconfirmed'
        return self.result if accepted else 'screened'


def evaluate(data,options):
    reference=None
    for policy,mode in options:
        reviews=data[policy,mode]
        keys=[(r.block,r.frame,r.result=='uncertain') for r in reviews]
        if reference is None:
            reference=keys
        if not keys or len({k[:2] for k in keys})!=len(keys) or reference!=keys:
            raise ValueError('unmatched reviews')
        for floor in FLOORS:
            events=tuple(r.classify(floor) for r in reviews)
            yield (policy,mode,floor),Counter(events),events


def choose(arms,cost):
    """Ties prefer fewer issued errors, then first in fixed grid order."""
    if cost not in COSTS or not arms:
        raise ValueError('missing cost or alternatives')
    def score(k):
        counts=arms[k]
        return counts['correct']-cost*counts['wrong'],-counts['wrong']
    return max(arms,key=score)


def transitions(reference,events):
    if len(reference)!=len(events) or any(x.startswith('uncertain')!=y.startswith('uncertain')
                                          for x,y in zip(reference,events)):
        raise ValueError('different scoring frame sets')
    def changes(a,b,event):
        return sum(x!=event and y==event for x,y in zip(a,b))
    return dict(new_correct=changes(reference,events,'correct'),
                lost_correct=changes(events,reference,'correct'),
                new_wrong=changes(reference,events,'wrong'),
                avoided_wrong=changes(events,reference,'wrong'))
