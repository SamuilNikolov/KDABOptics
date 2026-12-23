"""Bounded online version of the angular floor and the two-window comparison."""
from collections import deque
import math

import numpy as np

from .block_contrast import LIMITED,N,PRE,RULES,W,WIDE,variance
from .displacement import project
from .joint_change import FLOOR
from .transverse_region import distance,region

SCREENED = ('robust45','robust5','robust55')


def level(q,peak):
    """Reconstruct the 0.06 degree extra angular radius using the current position window."""
    t,_,_,ranges,_ = zip(*q)
    sigma,rho,k = FLOOR
    dt = abs(np.subtract.outer(t,t))/.2
    extra = np.mean(sigma**2*rho**dt-9.*.9**dt)
    angular = math.radians(.06)*float(np.mean(ranges))
    radius = max(peak['radius_m'],k*math.sqrt((peak['scale_m']/peak['inflation'])**2+extra+angular**2))
    high = distance(peak['center_m'],peak['velocity_mps'],peak['bound_s'])>radius
    return radius,high


def contrast(q):
    t,b,y,d,u = (np.array(a) for a in zip(*q))
    dt = abs(t[:,None]-t)/.2
    delta = W@y
    after = y[PRE:].mean(axis=0)
    velocity = b[PRE]@(u[-1]-u[0])*(d.mean()/(t[-1]-t[0]))
    z = d*W
    optical = math.radians(.06)**2*max(z@z,z@(.95**dt)@z)+math.radians(.03)**2*z.sum()**2
    scales = {k:math.sqrt(variance(dt[None],model)[0]+optical)
              for k,model in [('limited',LIMITED),('wide',WIDE)]}
    score = {k:distance(delta,velocity,bound)/scales[model]
             for k,(model,bound,_) in RULES.items()}
    return dict(first_s=float(t[0]),last_s=float(t[-1]),split_s=float(t[PRE]),
                bracket_s=[float(t[PRE-1]),float(t[PRE])],
                aligned=bool(delta@after>.7*math.hypot(*delta)*math.hypot(*after)),
                delta=delta,velocity=velocity,scales=scales,score=score)


class Rolling:
    """Only emit a contrast after the confirming sample. Do not revise older records."""
    def __init__(self):
        self.last = -math.inf
        self.key = None
        self.q = deque(maxlen=N)
        self.peaks = deque(maxlen=3)

    def push(self,p):
        if not self.last<p.stamp<math.inf:
            raise ValueError('invalid stamp')
        obs = p.observation
        sample = project(obs,p.point) if obs is not None and p.point is not None else None
        key = (p.epoch,obs['track'],tuple(obs['eye_enu'])) if sample and p.epoch is not None else None
        if key is None or key!=self.key or not .1-1.e-7<=p.stamp-self.last<=.3+1.e-7:
            self.q.clear()
            self.peaks.clear()
        self.key,self.last = key,p.stamp
        if key is None:
            return None
        ray = np.asarray(obs['ray_enu'],float)
        self.q.append((p.stamp,*sample,ray/np.linalg.norm(ray)))
        if len(self.q)<N:
            return None
        self.peaks.append(contrast(self.q))
        if len(self.peaks)<3:
            return None
        a,b,c = self.peaks
        valid = [k for k,(_,_,limit) in RULES.items() if b['aligned'] and b['score'][k]>=limit
                 and a['score'][k]<b['score'][k]>=c['score'][k]]
        out = {k:b[k] for k in ('first_s','last_s','split_s','bracket_s','aligned')}
        out.update(score=b['score'],active=valid,confirmed_s=p.stamp,
                   contrast_right_up_m=b['delta'].tolist(),velocity_mps=b['velocity'].tolist(),
                   wide_scale_m=b['scales']['wide'],limited_scale_m=b['scales']['limited'],
                   nearest_m=distance(b['delta'],b['velocity'],.25))
        return out


class Companion:
    """Use the same Reporter support as the ordinary CLI, including historical links."""
    def __init__(self):
        self.blocks = Rolling()
        self.previous = False

    def push(self,p,reporter,peak,changes):
        block = self.blocks.push(p)
        q = reporter.monitor.rapid.geometry.q
        if peak.get('status')!='measured':
            self.previous = False
            return dict(status=peak['status'],block=None)
        radius,high = level(q,peak)
        slow = self.previous and high
        self.previous = high
        jump = next((a for a in changes['changes'] if 'joint5' in a['methods']),None)
        active = slow or jump is not None
        result = dict(status='measured',level_radius_m=radius,level=slow,
                      jump=jump is not None,angle60=active,block=block,methods={})
        for name in SCREENED:
            if active:
                source = 'jump' if jump else 'level'
                estimate = jump['optical_jump_right_up_m'] if jump else peak['center_m']
            elif block and name in block['active']:
                source = 'contrast'
                estimate = block['contrast_right_up_m']
            else:
                continue
            result['methods'][name] = dict(source=source,right_up_m=estimate)
        if block:
            block['timing_only'] = region(block['contrast_right_up_m'],block['velocity_mps'],.25,
                                          block['wide_scale_m'],0.)
        return result
