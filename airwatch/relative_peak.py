"""Calibrate the top score against preceding exposures only."""
from collections import deque
from math import isfinite
from statistics import mean


def history(stream,seconds):
    if not isfinite(seconds) or seconds<=0:
        raise ValueError('invalid horizon')
    recent=deque()
    previous=None
    for i,t,s in stream:
        if (not isfinite(t) or previous is not None and previous>=t
                or s is not None and not isfinite(s)):
            raise ValueError('invalid stream')
        while recent and recent[0][0]<t-seconds:
            recent.popleft()
        # Freeze before consuming the current score. Missing scores still advance time.
        yield i,len(recent),mean(r[1] for r in recent) if len(recent)>=5 else None
        if s is not None:
            recent.append((t,s))
        previous=t


def screen(score,prior,rule,floor):
    if score is None:
        return 'unconfirmed'
    if rule=='absolute':
        return 'accepted' if score>=floor else 'screened'
    if prior is None:
        return 'warmup'
    gap=score-prior-floor
    if abs(gap)<=2.e-5:
        return 'precision'
    return 'accepted' if gap>0. else 'screened'
