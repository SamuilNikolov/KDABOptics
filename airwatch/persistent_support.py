"""Measure sustained directional evidence separately from the Peak uncertainty region."""
from collections import deque
import math

import numpy as np

from .memory_scale import Monitor

# Candidate, minimum number of consecutive positive nominal votes, and
# minimum number of recent votes exceeding the candidate uncertainty radius.
POLICIES = dict(fast=('fast',2,2),peak=('peak',2,2),
                nominal11=('nominal',11,11),nominal21=('nominal',21,21),
                moderate11=('moderate',11,7),moderate21=('moderate',21,12),
                screened11=('screened',11,5),strict11=('strict',11,5))


class Direction:
    """Compare the most recent timing-adjusted separation with each earlier direction."""
    def __init__(self):
        self.history = deque(maxlen=max(p[1] for p in POLICIES.values()))

    def update(self,row):
        if row is None or row['score']<=4.:
            self.history.clear()
            return dict.fromkeys(POLICIES,False)
        g = row['geometry']
        v = np.asarray(g['velocity_mps'],float)
        x = np.asarray(g['center_m'],float)
        d = float(v@v)
        shift = min(g['bound_s'],max(-g['bound_s'],float(v@x)/d)) if d else 0.
        nearest = x-v*shift
        norm = float(np.linalg.norm(nearest))
        if not 0.<norm<math.inf:
            raise ValueError('invalid optical vote')
        direction = nearest/norm
        votes = {k for k,_,_ in POLICIES.values() if row['votes'][k]}
        self.history.append((direction,votes))
        answers = {}
        for name,(k,n,needed) in POLICIES.items():
            # Fast and Peak keep their original two-vote rules. New support
            # never removes an existing Peak response, and never modifies its radius.
            active = row['votes'][k]>=2 if n==2 else row['votes']['peak']>=2
            if not active and n>2 and len(self.history)>=n and k in votes:
                recent = list(self.history)[-n:]
                active = (sum(k in yes for _,yes in recent)>=needed and
                          all(float(old@direction)>=.75 for old,_ in recent))
            answers[name] = bool(active)
        return answers


class Observer:
    def __init__(self):
        self.monitor = Monitor()
        self.direction = Direction()

    def push(self,packet):
        row = self.monitor.push(packet)
        votes = self.direction.update(row)
        return row,votes
