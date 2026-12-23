"""Continuously compare a known track with a position feed. No onset or labels."""
from collections import deque

from .displacement import project
from .rapid_scale import Rapid
from .transverse_trend import slope_fit

DURATIONS = (8, 16, 30)
CLOCKS = ('common','step')
METHODS = ('nominal','roughness','fast','peak','buffered')
HZ = 5


class Monitor:
    """Position decisions at 5 Hz and overlapping discrepancy slopes once per second."""
    def __init__(self):
        self.rapid = Rapid()
        self.history = deque(maxlen=1+HZ*max(DURATIONS))
        self.count = 0
        self.streak = {}

    def push(self, packet):
        row = self.rapid.push(packet)
        if len(self.rapid.geometry.q)<=1:
            self.history.clear()
            self.streak.clear()
            self.count = 0
        if not self.rapid.geometry.q:
            return None
        self.history.append((packet.stamp,*project(packet.observation,packet.point)))
        self.count += 1
        if row is None:
            return None
        result = dict(mean=row, trends={})
        if self.count%HZ:
            return result
        t,b,y,d = zip(*self.history)
        for seconds in DURATIONS:
            n = 1+seconds*HZ
            if len(t)<n:
                continue
            fit = slope_fit(t[-n:],b[-n:],y[-n:],d[-n:])
            alerts = {}
            for clock in CLOCKS:
                score = fit['timing'][clock]['required_mps']/fit['scale_mps']
                for method in METHODS:
                    key = seconds,clock,method
                    factor = row['factors'][method]
                    self.streak[key] = self.streak.get(key,0)+1 if factor and score>4.*factor else 0
                    alerts[clock,method] = self.streak[key]>=2
            result['trends'][seconds] = dict(fit=fit,alerts=alerts)
        return result
