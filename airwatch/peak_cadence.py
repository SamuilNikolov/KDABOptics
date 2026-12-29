"""Trace replay of detector backlog, dropped frames and the same landmark reviews."""
from bisect import bisect_right
from math import isfinite


POLICIES=('fifo','latest','drop_busy')


def dispatch(releases,costs,mode):
    """Map original frame indices to service and completion times, in milliseconds.

    'latest' holds at most one waiting exposure, replacing it on arrival.
    'drop_busy' keeps no waiting exposure. A release exactly at completion
    can start immediately under either policy.
    """
    if (mode not in POLICIES or len(releases)!=len(costs)
            or not all(isfinite(t) for t in releases)
            or not all(isfinite(c) and c>=0 for c in costs)
            or any(b<=a for a,b in zip(releases,releases[1:]))):
        raise ValueError('invalid service trace')
    output=[None]*len(costs)
    end=float('-inf')
    i=0
    while i<len(costs):
        if mode=='latest' and end>=releases[i]:
            i=bisect_right(releases,end,lo=i)-1
        elif mode=='drop_busy' and end>releases[i]:
            i+=1
            continue
        start=max(releases[i],end)
        end=start+costs[i]
        output[i]=(start,end)
        i+=1
    return output
