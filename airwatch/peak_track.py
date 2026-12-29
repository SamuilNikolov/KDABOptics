"""Causal path selection among distinct current engine pairs, with optional abstention."""
from dataclasses import dataclass
from math import exp, isfinite

from .rear_peaks import distance

# Maximum candidates, memory in seconds, minimum number of linked exposures.
MODES={'winner':(1,0.,1),'winner_confirm':(1,.2,3),
       'four':(4,.2,1),'twelve':(12,.2,1),'short':(12,.08,1),
       'long':(12,.5,1),'confirm':(12,.2,3)}
GAP=.18
FLOOR=.40
CAP=.18


@dataclass(frozen=True)
class Path:
    rank: int
    merit: float
    frames: int
    parent: int | None


def follow(stream,mode):
    """The previous exposure can support multiple alternatives. Never revise old decisions."""
    limit,memory,required=MODES[mode]
    previous=[]
    last=None
    for t,candidates in stream:
        if not isfinite(t) or last is not None and t<=last:
            raise ValueError('non-monotone exposure')
        dt=0. if last is None else t-last
        if dt>GAP or not memory:
            previous=[]
        if any(not all(map(isfinite,(*p.coords(),p.spacing,p.score))) or p.spacing<=0.
               or p.x1>=p.x2 or p.score<=0. for p in candidates):
            raise ValueError('invalid pair')
        current=[]
        for j,p in enumerate(candidates[:limit],1):
            reward=0.
            parent=None
            for q,state in previous:
                d,s=distance(p,q)
                # Allow center motion and quantization to adjacent template scales.
                motion=d/(.12+1.8*dt)
                scale=s/(.17+.6*dt)
                if max(motion,scale)>1.:
                    continue
                carry=min(CAP,state.merit-FLOOR)*exp(-dt/memory)-.06*(motion**2+scale**2)
                if carry>reward:
                    reward=carry
                    parent=state
            current.append((p,Path(j,p.score+reward,1+parent.frames if parent else 1,
                                  parent.rank if parent else None)))
        hit=max((r for _,r in current if r.frames>=required),key=lambda r:r.merit,default=None)
        yield hit,('accepted' if hit else 'unconfirmed' if current else 'no_candidate'),[r for _,r in current]
        previous=current
        last=t
