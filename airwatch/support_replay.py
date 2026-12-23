"""Reconstruct only recorded decision windows, without searching for a better peak."""
import math

import numpy as np

from .gap_evidence import GapScan,Packet
from .phase_inputs import BEGIN,EYE,displacement
from .prior_scatter import PriorScatter,adjusted
from .transverse_guard import screen


def reconstruct(scene,hz,delta,decision):
    """Recompute the three causal fits behind a previously recorded decision time."""
    i = int(np.searchsorted(scene.exposure,decision))
    if i==len(scene.exposure) or scene.exposure[i]!=decision:
        raise ValueError('unrecognized decision time')
    engine = GapScan(hz,2)
    start = i-engine.model.history.maxlen-1
    if start<0 or scene.t[start]<BEGIN:
        raise ValueError('insufficient history for recorded peak')
    history = PriorScatter(hz)
    for j in range(i+1):
        observation = dict(track=1,eye_enu=EYE,ray_enu=scene.observed[j])
        packet = Packet(float(scene.t[j]),float(scene.exposure[j]),
                        scene.points[j]+scene.noise[j]+delta[j],j,observation,1)
        prior = history.push(packet)
        if j>=start:
            event = engine.push(packet)
    if not event or not event['peak'] or event['decision_s']!=decision or adjusted(event,prior)<5.:
        raise ValueError('recorded adjusted peak did not reproduce')
    return event,prior


def audit(scene,hz,sign,row):
    """Only previously aligned and supported adjusted peaks can lose support."""
    if not row['adaptive_support']:
        return None
    delta = displacement(scene,row['case'],sign)
    event,prior = reconstruct(scene,hz,delta,row['adaptive_s'])
    i = int(np.searchsorted(scene.t,0.))
    if (not event['transverse_supported'] or event['onset_s']!=scene.t[i] or prior!=row['adaptive_scale']
            or not math.isclose(math.dist(event['enu_m'],delta[i]),row['adaptive_error_m'],abs_tol=1.e-7)):
        raise ValueError('mismatched report or optical evidence')
    return screen(event,prior)
