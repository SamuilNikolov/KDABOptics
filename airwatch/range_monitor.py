"""Compare apparent-size changes at causal, time-guarded report jumps."""
from collections import deque
import math

import numpy as np

from .gap_evidence import GapScan
from .prior_scatter import PriorScatter,adjusted
from .range_contrast import METHODS,SIZES,compare


def assess(measured,jump):
    """The report peak suggests a time. Optical support requires observable range change.

    Both contrasts use the same reported positions, so agreement is only
    a consistency check, never an independent measurement of absolute depth.
    """
    if measured['status']!='available':
        return dict(status=measured['status'])
    if jump is None:
        return dict(status='no_report_step')
    expected = jump['range_m']
    observed = measured['change_m']
    if abs(expected)<25.:
        return dict(status='weak_radial_component')
    if abs(observed)<max(25.,3.*measured['scatter_m']):
        return dict(status='weak_span_contrast')
    if expected*observed<=0. or abs(observed-expected)>max(15.,.35*abs(expected)):
        return dict(status='conflicting_size')
    return dict(status='consistent')


class Monitor:
    """Five reports per second. Delay a contrast until both sides and the local peak exist."""
    def __init__(self):
        self.scan = GapScan(5,2)
        self.prior = PriorScatter(5)
        self.history = deque(maxlen=2*max(SIZES)+1)
        self.events = {}

    def push(self,packet):
        self.history.append(packet)
        prior = self.prior.push(packet)
        e = self.scan.push(packet)
        if (e and e['peak'] and 1.5 in e['budgets'] and adjusted(e,prior)>=5.):
            center = next(p for p in self.history if p.stamp==e['onset_s'])
            if center.observation is not None:
                ray = np.asarray(center.observation['ray_enu'])
                radial = float(ray@e['enu_m'])
                if not math.isfinite(radial):
                    raise ValueError('invalid radial projection')
                self.events[e['onset_s']] = dict(range_m=radial,decision_s=e['decision_s'],
                                                 track=center.observation['track'])
        h = list(self.history)
        self.events = {stamp:event for stamp,event in self.events.items() if stamp>=h[0].stamp}
        for n in SIZES:
            # Peak decision needs three additional reports from the first
            # changed packet. A half-width of three has only two of them.
            lag = max(3,n-1)
            i = len(h)-1-lag
            if i<n:
                continue
            onset = h[i].stamp
            jump = self.events.get(onset)
            for method in METHODS:
                sample = compare(h[i-n:i+n],n,method)
                verdict = assess(sample,jump)
                yield dict(half=n,method=method,onset_s=onset,decision_s=packet.available,
                           sample=sample,jump=jump,status=verdict['status'])
