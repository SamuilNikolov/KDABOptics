"""Same-view control calibration without position timestamps or network refitting."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import image_context as context
from . import image_geometry_trials as repeat

cache = context.cache
base = context.base
MODEL = base.MODEL.with_name('image_local.json')
METHODS = ('broad',*context.METHODS)
POLICIES = ('external','natural','mixture','pooled','worst','matched')
RATES = dict(strict=.001,wide=.005)


def identity(spec):
    return sha256(json.dumps(spec,sort_keys=True,separators=(',',':'),
                             allow_nan=False).encode()).hexdigest()


def observe(ds,weights,signs=base.epoch.SIGNS):
    for idx,ok,x,labels,y in base.arms(ds,signs):
        long,z = context.window(ok,x)
        extra = labels&base.lag(base.lag(labels))
        scores = context.evidence(z[long],weights)
        yield idx,dict(broad=(ok,base.infer(x[ok],weights['frozen']),labels),
                       **{name:(long,pair,extra) for name,pair in scores.items()}),y


def maxima(ds,weights):
    idx,scores,_ = next(observe(ds,weights,(0.,)))
    result = {}
    for name,(ok,(score,_),_) in scores.items():
        peak = np.zeros((len(ds[1]),2))
        np.maximum.at(peak,idx[ok],score)
        result[name] = peak
    return result


def thresholds(peak):
    return {budget:[base.epoch.previous.cut(v,1,alpha/2.) for v in peak.T]
            for budget,alpha in RATES.items()}


def calibrate(ds,weights,split):
    panels = {}
    for case in (*cache.CASES,'train_many'):
        panels[case] = maxima(cache.variant(ds,case,split),weights)
    output = {}
    for name in METHODS:
        train = np.stack([panels[k][name] for k in cache.BROAD])
        output[name] = dict(natural=thresholds(train[0]),
                            mixture=thresholds(panels['train_many'][name]),
                            pooled=thresholds(train.reshape(-1,2)),
                            worst=thresholds(train.max(0)),
                            matched={k:thresholds(panels[k][name]) for k in cache.CASES})
    return output


def validate(spec,network):
    if spec['version']!=1 or spec['network']!=identity(network):
        raise ValueError('incompatible local calibration')
    for method in METHODS:
        for policy in POLICIES:
            entry = spec['cuts'][method][policy]
            budgets = [entry[k] for k in cache.CASES] if policy=='matched' else [entry]
            for item in budgets:
                c = np.asarray([item[b] for b in RATES])
                if c.shape!=(2,2) or not np.isfinite(c).all() or (c<0.).any() or (c[1]>c[0]).any():
                    raise ValueError('invalid local thresholds')
    return spec


def cutoff(spec,method,policy,budget,case=None):
    if policy=='matched' and case not in cache.CASES:
        raise ValueError('matched calibration requires a known scenario')
    entry = spec['cuts'][method][policy]
    return (entry[case] if policy=='matched' else entry)[budget]


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=context.MODEL)
    a = p.parse_args()
    network = context.validate(json.loads(a.model.read_text()))
    weights = network['weights']
    outside = calibrate(base.epoch.study.data(a.root,'cal'),weights,'cal')
    local = calibrate(repeat.data(a.root,name=repeat.CACHE),weights,'test')
    for method in METHODS:
        local[method]['external'] = outside[method]['worst']
        if method!='broad' and not np.allclose(outside[method]['worst']['strict'],
                network['cuts'][method]['several'],rtol=0.,atol=1.e-10):
            raise ValueError('reference calibration changed')
    spec = validate(dict(version=1,network=identity(network),cuts=local),network)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
