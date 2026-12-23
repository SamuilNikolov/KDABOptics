"""Packet-wise slow level and abrupt change evidence for a single optical link."""
from collections import deque
import math

import numpy as np

from .joint_change import CHANNELS, FLOOR, KEEP, POLICIES
from .rapid_scale import Rapid
from .step_evidence import StepHistory


class Observer:
    def __init__(self):
        self.rapid = Rapid()
        self.reset()

    def reset(self):
        self.history = StepHistory(5)
        self.jumps = deque(maxlen=KEEP)
        self.previous = self.soft = False

    def push(self,packet):
        row = self.rapid.push(packet)
        q = self.rapid.geometry.q
        if len(q)<=1:
            self.reset()
        jump = self.history.step(packet.stamp,packet.point,packet.observation) if q else None
        if row is None:
            return None,dict.fromkeys(POLICIES,False)

        sigma,rho,multiplier = FLOOR
        t = np.array([a[0] for a in q])
        dt = abs(t[:,None]-t)/.2
        extra = np.mean(sigma**2*rho**dt-9.*.9**dt)
        geometry = row['geometry']
        scale = geometry['scale_m']
        factor = row['factors']['peak']
        radius = max(4.*scale*factor,multiplier*math.sqrt(scale**2+extra))
        row['slow_radius'] = radius
        high = row['score']*scale>radius
        low = row['score']>2.5
        peak = row['votes']['peak']>=2
        active = high and self.previous
        levels = dict(soft=self.soft and low,nominal=row['votes']['nominal']>=2,peak=peak)
        self.previous,self.soft = high,low
        votes = dict(peak=peak,floor=active)
        row['onsets'] = {}
        change = None
        if jump is not None:
            visual = jump['visual']
            if visual['status']!='available':
                raise ValueError('inconsistent linked change history')
            agree = visual['vector_difference_m']<=max(3.*jump['noise_m'],.35*jump['magnitude_m'])
            guarded = jump['time_score']/max(1.,factor/max(1.,jump['scatter']))
            step = np.array([visual['right_m'],visual['up_m']])
            change = (guarded if agree else 0.,visual['score'],step,jump['onset_s'])
            row['change'] = jump
        self.jumps.append(change)
        center = np.asarray(geometry['center_m'])
        for key,(guard,visual,level) in CHANNELS.items():
            votes[key] = active
            if level is None:
                if change and change[0]>=guard and change[1]>=visual:
                    votes[key] = True
                    row['onsets'][key] = change[3]
            elif levels[level]:
                for event in reversed(self.jumps):
                    if not event:
                        continue
                    score,strength,step,onset = event
                    if (score>=guard and strength>=visual and
                            center@step>.7*np.linalg.norm(center)*np.linalg.norm(step)):
                        votes[key] = True
                        row['onsets'][key] = onset
                        break
        return row,votes
