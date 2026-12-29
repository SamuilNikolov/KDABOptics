"""Causal continuity checks on sparse proposals. Templates and pixels are frozen upstream."""
from dataclasses import dataclass
from math import hypot, isfinite

# pool alternative spacings, score floor, eligible link type
RULES = {'full':(False,0.,'none'), 'score50':(False,.50,'none'),
         'scale':(False,0.,'scale'), 'motion':(False,0.,'motion'),
         'motion50':(False,.50,'motion'), 'pool':(True,0.,'motion'),
         'pool50':(True,.50,'motion'), 'pool55':(True,.55,'motion')}
GRIDS = ('full','alternate','coarse','refine')
HISTORY_S = 2.1
SCALE = 1.65
CENTER = 1.25


@dataclass(frozen=True)
class Pair:
    grid: str
    score: float
    xy: tuple

    def __post_init__(self):
        if (self.grid not in GRIDS or len(self.xy)!=4 or self.xy[2]<=self.xy[0]
                or not all(map(isfinite,(*self.xy,self.score)))):
            raise ValueError('bad candidate')

    @property
    def spacing(self):
        a,b,c,d=self.xy
        return hypot(c-a,d-b)

    @property
    def center(self):
        a,b,c,d=self.xy
        return ((a+c)/2.,(b+d)/2.)


def consistent(a,b,dt,kind):
    if kind not in ('scale','motion') or not 0.<dt<=HISTORY_S:
        raise ValueError('invalid temporal link')
    small,big=sorted((a.spacing,b.spacing))
    x,y=a.center
    u,v=b.center
    return (big/small<=SCALE**dt and
            (kind=='scale' or hypot(x-u,y-v)<=CENTER*(small+big)*.5*dt))


def follow(stream,rule):
    """Admit proposals backed by an earlier candidate, even if it was itself unconfirmed."""
    pool,floor,kind=RULES[rule]
    prior=[]
    prev=None
    for t,choices in stream:
        if (not isfinite(t) or prev is not None and t<=prev
                or len({p.grid for p in choices})!=len(choices)):
            raise ValueError('times must increase and grids must be unique')
        prev=t
        prior=[item for item in prior if t-item[0]<=HISTORY_S]
        valid=[p for p in choices if pool or p.grid=='full']
        now=sorted((p for p in valid if p.score>=floor),
                   key=lambda p:(-p.score,GRIDS.index(p.grid)))
        reason='no_pair' if not valid else 'weak' if not now else 'unconfirmed'
        chosen=witness=None
        for p in now:
            if kind!='none':
                witness=next(((s,q) for s,group in reversed(prior) for q in group
                              if consistent(q,p,t-s,kind)),None)
                if witness is None:
                    continue
            chosen=p
            reason='accepted'
            break
        prior.append((t,now))
        yield chosen,reason,witness
