"""Use timing evidence to choose an optical screen at the current release."""
import math

import numpy as np

from .receipt_switch import FIELDS
from .speed_gate import probability
from .speed_gate_train import logistic

RULES = ('joint','gap','phase','combined','learned')
SCANS = ('both','blend')


def features(timing):
    if timing.ndim!=2 or timing.shape[1]!=len(FIELDS) or not np.isfinite(timing).all():
        raise ValueError('invalid cadence data')
    v = dict(zip(FIELDS,timing.astype(float).T,strict=True))
    split,delta,coherence = v['split'],v['gaps'],v['tight']
    # No absolute phase, reporting timestamp, count, position or trajectory.
    x = np.column_stack((np.log1p(split),v['contrast'],coherence,delta,
                         np.log1p(v['unusual']),v['narrow'],np.log1p(v['joint']),
                         abs(v['phase']),delta*coherence,np.minimum(delta,.1),
                         v['contrast']*coherence))
    return x


def evidence(timing,model):
    x = features(timing)
    v = dict(zip(FIELDS,timing.astype(float).T,strict=True))
    return dict(joint=v['joint'],gap=v['gaps'],phase=v['split'],
                combined=v['joint']+.4*v['unusual']*v['tight']**2,
                learned=probability(x,model))


def fit(timing,labels):
    return logistic(features(timing),labels.astype(float))


def pick(timing,responses,spec):
    """Each row uses only its own prefix. A rejected scan has zero distance."""
    if responses.shape!=(len(timing),3) or not np.isfinite(responses).all():
        raise ValueError('three finite optical outputs required')
    out = dict(zip(('reference',*SCANS),responses.T,strict=True))
    for k,values in evidence(timing,spec['model']).items():
        threshold = spec['cuts'][k]
        if not math.isfinite(threshold):
            raise ValueError('bad calibration')
        for mode in SCANS:
            out[k+'_'+mode] = np.where(values>threshold,out[mode],out['reference'])
    return out
