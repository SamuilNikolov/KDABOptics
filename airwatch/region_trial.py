"""Measure simultaneous transverse coverage, power and resolution on analytical tracks."""
import math

import numpy as np

from .phase_inputs import CASES,displacement
from .phase_replay import packets
from .prior_scatter import PriorScatter
from .residual_scale import ResidualScale
from .transverse_region import Envelope,required

HZ = 5
METHODS = ('nominal','roughness','residual','minimum')
BOUNDS = (0.,.25)


def observe(stream):
    """Retain past-only scale estimates and rolling measurement geometry."""
    prior = PriorScatter(HZ)
    residual = ResidualScale(HZ)
    env = Envelope(HZ)
    for p in stream:
        a,b = prior.push(p),residual.push(p)
        row = env.push(p)
        if row is None:
            continue
        roughness,averages = a or 1.,b or 1.
        yield dict(row,calibrated=a is not None and b is not None,
                   scales=(1.,roughness,averages,min(roughness,averages)))


def targets(scene,delta,case):
    """Score spatial disagreement only. In the delay case timing is a nuisance."""
    if case=='delay':
        return np.zeros((len(delta),2))
    transverse = np.stack([scene.right,np.cross(scene.right,scene.ray)],axis=1)
    return np.einsum('ijk,ik->ij',transverse,delta)


def audit(scene,delta,case,measured):
    """Project injected truth after the comparator has finished, using the same packet support."""
    target = targets(scene,delta,case)
    for r in measured:
        if r['last_s']<0.:
            continue
        left,right = np.searchsorted(scene.t,[r['first_s'],r['last_s']])
        if (right-left+1!=r['samples'] or scene.t[left]!=r['first_s'] or scene.t[right]!=r['last_s']
                or not r['calibrated']):
            raise ValueError('mismatched or uncalibrated station window')
        # Component axes follow the true ray at each timestamp. Compare a
        # mean with a mean, including the transition through the window.
        truth = np.mean(target[left:right+1],axis=0)
        center = np.array(r['center_m'])
        for bound in BOUNDS:
            row = dict(r,bound_s=bound)
            upper = max(np.linalg.norm(center+sign*bound*np.array(r['velocity_mps'])) for sign in (1,-1))
            yield dict(t=r['decision_s'],bound=bound,scales=r['scales'],unit_m=r['scale_m'],
                       expected_m=math.hypot(*truth),error_m=math.hypot(*(center-truth)),
                       required=required(row,truth),score=required(row,[0.,0.]),outer_m=float(upper))


def summarize(samples):
    """Keep sufficient statistics so calibration never needs to repeat inference."""
    group = list(samples)
    for bound in BOUNDS:
        rows = [r for r in group if r['bound']==bound]
        t = np.array([r['t'] for r in rows])
        if len(t)!=45 or np.any(np.diff(t)<=0.) or not 0.<t[0]<t[-1]<9.:
            raise ValueError('expected 45 continuous comparisons')
        tail = t>=5.
        scale = np.array([r['scales'] for r in rows])
        need = np.array([r['required'] for r in rows])
        score = np.array([r['score'] for r in rows])
        base = np.array([r['unit_m'] for r in rows])
        truth = np.array([r['expected_m'] for r in rows])
        outer = np.array([r['outer_m'] for r in rows])
        for i,method in enumerate(METHODS):
            factor = scale[:,i]
            req = need/factor
            signal = score/factor
            pair = np.minimum(signal[1:],signal[:-1])
            active = np.flatnonzero(pair>4.)
            unit = base*factor
            lower = np.maximum(0.,score*base-4.*unit)
            upper = outer+4.*unit
            yield dict(method=method,bound=bound,required=float(req.max()),
                       peak=float(pair.max()),violations=int(np.sum(req>4.)),
                       low_failures=int(np.sum(lower>truth+1.e-7)),
                       high_failures=int(np.sum(upper<truth-1.e-7)),
                       first_s=float(t[active[0]+1]) if len(active) else None,
                       late_lower_m=float(np.median(lower[tail])),
                       late_upper_m=float(np.median(upper[tail])),
                       late_truth_m=float(np.median(truth[tail])),
                       late_error_m=float(np.median([r['error_m'] for r in rows if r['t']>=5.])),
                       late_scale_m=float(np.median(unit[tail])),
                       initial_scale=float(factor[0]),final_scale=float(factor[-1]))


def block(scene,sign,cases=CASES):
    for case in cases:
        delta = displacement(scene,case,sign)
        measured = list(observe(packets(scene,delta)))
        for row in summarize(audit(scene,delta,case,measured)):
            yield dict(case=case,**row)
