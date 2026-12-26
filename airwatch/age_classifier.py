"""Single-response decisions from observable motion and ray-fit contrasts."""
import numpy as np

from .age_evidence import KEYS

REFERENCE = 'by_sign'
MODELS = ('motion','fusion','contrast','boost')
METHODS = (REFERENCE,*MODELS)
LIMITS = ('nominal','screen','strict')
MOTION = ('bridge_linear','bridge_predictive','bridge_local','bridge_bend',
          'rays_velocity','rays_spline')
# Do not train on a hand-selected mixture of the other scores.
ALL = KEYS[:-1]


def features(x,vision=True):
    """No target, label, paired difference or clock field enters prediction."""
    s = np.asarray(x['scores'],float)
    if (s.shape!=(len(KEYS),) or not np.isfinite(s).all() or
            type(x['sign'])!=int or x['sign'] not in (-1,1)):
        raise ValueError('unexpected evidence')
    signal,spread = float(x['signal']),float(x['disagreement'])
    if not (0.<=signal<=3. and 0.<=spread<=3.):
        raise ValueError('invalid motion strength')
    a = np.arcsinh(s[[KEYS.index(k) for k in (ALL if vision else MOTION)]])
    return np.concatenate((a,signal*a,spread*a))


def apply_model(data,params):
    z = np.clip(data/np.asarray(params['scale']),-4.,4.)
    if 'trees' in params:
        result = np.zeros(z.shape[:-1])
        for j,cut,left,right in params['trees']:
            result += np.where(z[...,j]<=cut,left,right)
        return result
    return z@np.asarray(params['weights'])+params['intercept']


def batch(inputs,spec):
    if spec['version']!=1 or spec['keys']!=list(KEYS):
        raise ValueError('incompatible score layout')
    output = np.empty((len(inputs),len(METHODS)))
    if not inputs:
        return output
    signs = np.array([x['sign'] for x in inputs])
    for vision in (False,True):
        vectors = np.stack([features(x,vision) for x in inputs])
        for sign in (-1,1):
            mask = signs==sign
            if not mask.any():
                continue
            for index,name in enumerate(MODELS,1):
                if vision==(name!='motion'):
                    output[mask,index] = apply_model(vectors[mask],spec['models'][str(sign)][name])
    output[:,0] = [x['scores'][KEYS.index('rays_by_sign')] for x in inputs]
    if not np.isfinite(output).all():
        raise ValueError('invalid score')
    return output


def classify(x,spec):
    scores = batch([x],spec)[0]
    return {name:{level:bool(score>spec['thresholds'][level][name]) for level in LIMITS}
            for score,name in zip(scores,METHODS,strict=True)}
