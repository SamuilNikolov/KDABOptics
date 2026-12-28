"""Causal timing transfer from irregular camera output. No exposure truth enters the rules."""
from itertools import combinations
from math import isfinite
from typing import NamedTuple

RULES=('wall','pulse','ordinal','elapsed','anchor','vote')
MAX_GAP=3.2
MAX_ANCHOR=15.
TOL=.010
RATE=.001
ROUNDING=.001


class Reading(NamedTuple):
    wall: float
    ordinal: int
    timer: float
    pulse: float | None


def interval(center,radius):
    return center-radius,center+radius


def vote(candidates):
    """Hull of all times supported by two different inputs, or abstain."""
    parts=[]
    for a,b in combinations((x for x in candidates if x is not None),2):
        left,right=max(a[0],b[0]),min(a[1],b[1])
        if left<=right:
            parts.append((left,right))
    if not parts:
        return None
    return min(p[0] for p in parts),max(p[1] for p in parts)


def advance(mark,timer,maximum):
    if mark is None:
        return None
    dt=timer-mark.timer
    if not 0.<dt<=maximum:
        return None
    return interval(mark.pulse+dt,TOL+ROUNDING+dt*RATE)


def transfer(readings):
    """Run in order. The first mark cannot cast two votes on its own frame."""
    first=last=previous=None
    for r in readings:
        if (not all(isfinite(x) for x in r if x is not None)
                or not isinstance(r.ordinal,int) or r.ordinal<0
                or previous is not None and previous.ordinal>=r.ordinal):
            raise ValueError('invalid capture order or reading')
        previous=r
        direct=interval(r.pulse,TOL) if r.pulse is not None else None
        wall=interval(r.wall,.020)
        anchored=advance(first,r.timer,MAX_ANCHOR)
        fused=vote((direct,wall,anchored))
        count=elapsed=direct
        if direct is not None:
            if first is None:
                first=r
                anchored=direct
            last=r
        elif last is not None:
            dt=(r.ordinal-last.ordinal)/30.
            if dt<=MAX_GAP:
                count=interval(last.pulse+dt,TOL+dt*.002)
            elapsed=advance(last,r.timer,MAX_GAP)
        yield dict(wall=wall,pulse=direct,ordinal=count,elapsed=elapsed,anchor=anchored,vote=fused)
