"""Fit bounded sign-symmetric corrections and split calibration on development recordings."""
import argparse
import json
from math import ceil,copysign,exp,isfinite,log1p
from pathlib import Path

import numpy as np

from .track_revision import HORIZONS

ROOT = Path(__file__).resolve().parents[1]/'docs/metrics/latency936/revision'
MODEL = ROOT/'model.json'
POINTS = ('raw','threshold','ridge')
BANDS = ('nominal','calibrated','clock_budget')
INPUTS = ('constant','magnitude','sigma','speed','log_z','scatter','margin','strength','shift','growth')


def inputs(first,update):
    """Features available by this revision, normalized identically for both signs."""
    sign = copysign(1.,first['estimate'])
    z = first['z']
    return [1.,abs(update['estimate_m'])/40.,update['sigma_m']/6.,first['speed']/60.,
            log1p(z),min(4.,first['scatter']),1./(1.+max(0.,z-4.4)),log1p(first['strength']),
            sign*(update['estimate_m']-first['estimate'])/6.,
            min(4,update['n']-first['before']-first['after'])/4.]


def centre(first,update,method,coef):
    estimate = update['estimate_m']
    if method=='raw':
        return estimate
    if method=='threshold':
        # Sensitivity check for upward selection near a hard z threshold.
        adjust = -.8*exp(-.5*(first['z']-4.4)**2)
    elif method=='ridge':
        adjust = sum(a*b for a,b in zip(inputs(first,update),coef,strict=True))
    else:
        raise ValueError('unknown point estimator')
    limit = min(.25*abs(estimate),update['sigma_m'])
    correction = max(-limit,min(limit,adjust*update['sigma_m']))
    return estimate+copysign(1.,first['estimate'])*correction


def response_truth(record,sign,event):
    # A first decision that predates onset estimates a zero change, even if
    # a subsequent revision appears after the true displacement has begun.
    return 0. if event['early'] else int(sign)*record['size']


def train(records):
    x,y = [],[]
    for r in records:
        if r['role']!='train':
            raise ValueError('train only on development histories')
        for sign,event in r['arms'].items():
            if not event or not event['verified']:
                continue
            truth = response_truth(r,sign,event)
            first = event['first']
            for update in event['updates']:
                x.append(inputs(first,update))
                y.append(copysign(1.,first['estimate'])*(truth-update['estimate_m'])/update['sigma_m'])
    if len(y)<len(INPUTS):
        raise ValueError('insufficient training observations')
    a = np.asarray(x)
    penalty = np.eye(len(INPUTS))*len(a)*.005
    penalty[0,0] = 0.
    return np.linalg.solve(a.T@a+penalty,a.T@np.clip(y,-4.,4.)).tolist()


def worst(record,method,coef):
    score = None
    for sign,event in record['arms'].items():
        if not event:
            continue
        if not event['verified']:
            return float('inf')
        truth = response_truth(record,sign,event)
        for update in event['updates']:
            value = centre(event['first'],update,method,coef)
            miss = abs(value-truth)/update['sigma_m']
            score = max(0. if score is None else score,miss)
    return score


def calibrate(records,coef):
    # Group the control, both signs, and all three look-ahead durations for
    # a clip and timing profile. Never discard a bad optical association.
    errors = {m:[] for m in POINTS}
    for record in records:
        if record['role']!='calibrate':
            raise ValueError('calibration split required')
        for method in POINTS:
            score = worst(record,method,coef)
            if score is not None:
                errors[method].append(score)
    n = len(errors['raw'])
    rank = ceil(.9*(n+1))
    if rank>n:
        raise ValueError('insufficient calibration groups')
    quantiles = {k:sorted(v)[rank-1] for k,v in errors.items()}
    if not all(isfinite(q) and q>0 for q in quantiles.values()):
        raise ValueError('insufficient valid optical links')
    return dict(fields=list(INPUTS),horizons=list(HORIZONS),coef=coef,q=quantiles,groups=n,rank=rank)


def interval(first,update,method,band,spec):
    value = centre(first,update,method,spec['coef'])
    if band not in BANDS:
        raise ValueError('unknown uncertainty assumption')
    q = spec['q'][method] if band=='calibrated' else 1.6448536269514722
    half = q*update['sigma_m']
    if band=='clock_budget':
        half += .64*first['speed']
    return dict(low_m=value-half,centre_m=value,high_m=value+half,
                direction=1 if value>half else (-1 if value<-half else 0))


def tolerance(first,update,spec):
    """Clock-step allowance (seconds) at which the raw calibrated band touches zero."""
    item = interval(first,update,'raw','calibrated',spec)
    radius = .5*(item['high_m']-item['low_m'])
    return max(0.,abs(item['centre_m'])-radius)/first['speed']


def load(path=MODEL):
    spec = json.loads(path.read_text(encoding='utf8'))
    if (spec['fields']!=list(INPUTS) or spec['horizons']!=list(HORIZONS)
            or set(spec['q'])!=set(POINTS) or len(spec['coef'])!=len(INPUTS)
            or not all(isfinite(v) and v>0. for v in spec['q'].values())
            or not all(isfinite(v) for v in spec['coef'])):
        raise ValueError('invalid revision model')
    return spec


if __name__=='__main__':
    from .revision_trials import read
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    a = p.parse_args()
    fitted = train(read(a.folder,'train'))
    result = calibrate(read(a.folder,'calibrate'),fitted)
    with a.model.open('x',encoding='utf8',newline='\n') as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write('\n')
