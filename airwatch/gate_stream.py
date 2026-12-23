"""Bounded, opt-in stream for a named development release policy."""
from collections import deque
from math import hypot

import numpy as np

from .adaptive_contrast import LONG,N,screen
from .block_contrast import project
from .displacement import project as residual
from .refit_stream import History
from .release_gate import BASELINES,CLOCK,METHODS,RULES

CHOICES = METHODS[len(BASELINES):]


def branches(rows,block):
    """Screen a maximum using samples only through the packet before confirmation."""
    flags = set()
    if not block:
        return flags
    live = block['active']
    if 'robust45' in live:
        flags.add('cautious14')
    if 'robust5' in live:
        flags.add('strict5')
    elif 'timed' in live:
        n = LONG if len(rows)>LONG else N
        before = list(rows)[-n-1:-1]
        if len(before)!=n or before[-1][0]!=block['last_s']:
            raise ValueError('mismatched release history')
        t,x,_ = (np.array(a)[None] for a in zip(*before))
        test = screen(t,x,np.array([block['limited_scale_m']]),np.array([block['nearest_m']]))
        for k,name in (('cautious14','cautious14'),('strict30','strict5')):
            if k in test and test[k]['accepted'][0]:
                flags.add(name)
    return flags


class Stream:
    """Consume the same linked packets as Companion, leaving ordinary decisions unchanged."""
    def __init__(self,method):
        if method not in CHOICES:
            raise ValueError('expected a release candidate')
        self.method = method
        self.branch,rule = method.split('_')
        self.step,self.current,self.timed = RULES[rule]
        self.rows = deque(maxlen=LONG+1)
        self.history = History()

    def push(self,p,peak,comparison):
        o = p.observation
        sample = residual(o,p.point) if o is not None and p.point is not None and p.epoch is not None else None
        if sample is None:
            self.rows.clear()
            self.history = History()
        else:
            key = p.epoch,o['track'],tuple(o['eye_enu'])
            if key!=self.history.key or abs(p.stamp-self.history.last-.2)>.1000001:
                self.rows.clear()
            self.rows.append((p.stamp,np.asarray(p.point,float)-key[-1],sample[1]))
        out = dict(method=self.method,status=comparison['status'],active=False)
        if comparison['status']!='measured' or sample is None:
            if sample is not None:
                self.history.push(p,False)
            elif comparison['status']=='measured':
                raise ValueError('measured without usable geometry')
            return out
        block = self.branch in branches(self.rows,comparison['block'])
        short = comparison['jump'] or block
        fit = self.history.push(p,short)
        keep = False
        if short:
            out['step_status'] = fit['status']
            if fit['status']=='measured':
                f = fit['linked']
                v = np.array(f['velocity_mps'])
                current = np.mean([x[2] for x in list(self.rows)[-3:]],axis=0)
                level = hypot(*(project(current,v,CLOCK) if self.timed else current))
                change = f['minimum_timing_only_m']
                keep = change>=self.step and level>=self.current
                out.update(minimum_step_m=change,current_m=level,current_timing_adjusted=self.timed,
                           step_accepted=keep)
        if keep and comparison['jump']:
            branch = 'jump'
        elif comparison['level']:
            branch = 'level'
        elif keep and block:
            branch = 'block'
        else:
            return out
        if branch=='level':
            out.update(estimate='rolling_mean',right_up_m=peak['center_m'])
        else:
            out.update(estimate='linked_step',right_up_m=f['optical_right_up_m'],split_s=f['split_s'])
        out.update(active=True,source=branch)
        return out
