"""Compare three and five measured releases with matched eligibility and hard negatives."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_cache as cache

base = cache.base
MODEL = base.MODEL.with_name('image_context.json')
WIDTH = 60
NETWORKS = ('short','five','hard','age','joint')
METHODS = ('frozen',*NETWORKS,'consensus')
POLICIES = cache.POLICIES


def window(ok,x):
    # Three adjacent valid triples imply five consecutive, linked observations.
    prev = np.maximum(np.arange(len(ok))-1,0)
    earlier = prev[prev]
    eligible = ok&ok[prev]&ok[earlier]
    return eligible,np.column_stack((x,x[earlier,4:12],x[earlier,12:]))


def arms(ds,signs=base.epoch.SIGNS):
    for idx,ok,x,labels,y in base.arms(ds,signs):
        ready,z = window(ok,x)
        # report.first verifies this mask at both the current and preceding rows.
        yield idx,ready,z,labels&base.lag(base.lag(labels)),y


def masked(x):
    out = x.copy()
    out[:,base.WIDTH:] = 0.
    return out


def train(ds,reference):
    tape = cache.variant(ds,'train_many','fit')
    age = tape[3][:,1]-tape[3][:,9]
    data = []
    for s,(index,ready,z,labels,y) in zip(base.epoch.SIGNS,arms(tape),strict=True):
        verified = labels&base.lag(labels)
        controls = index if s==0. else np.full_like(index,-1)
        target = np.where(verified,y,0.)
        data.append(np.column_stack((z[ready],target[ready],age[ready],controls[ready])))
    values = np.concatenate(data)
    x = values[:,:WIDTH]
    y,t,groups = values[:,WIDTH:].T
    weights = dict(frozen=reference['weights']['broad'])
    for name in NETWORKS:
        mode = 'auxiliary' if name in ('age','joint') else 'history'
        controls = groups.astype(int) if name in ('hard','joint') else None
        sample = (masked(x) if name=='short' else x,y,t)
        weights[name] = base.fit(sample,mode,controls=controls)
        print(name,weights[name]['counts'],flush=True)
    return weights


def evidence(x,weights):
    scores = dict(frozen=base.infer(x[:,:base.WIDTH],weights['frozen']))
    for name in NETWORKS:
        scores[name] = base.infer(masked(x) if name=='short' else x,weights[name])
    a,b = scores['hard'],scores['joint']
    scores['consensus'] = np.minimum(a[0],b[0]),.5*(a[1]+b[1])
    return scores


def observations(ds,weights,signs=base.epoch.SIGNS):
    for idx,ok,x,labels,y in arms(ds,signs):
        yield idx,ok,evidence(x[ok],weights),labels,y


def batches(ds,spec,policy):
    for idx,ok,scores,labels,y in observations(ds,spec['weights']):
        screens = {key:base.select(ok,*pair,spec['cuts'][key][policy]) for key,pair in scores.items()}
        yield idx,None,screens,labels,y


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unknown five-report study')
    base.validate_network(spec['weights']['frozen'],'history')
    for name in NETWORKS:
        mode = 'auxiliary' if name in ('age','joint') else 'history'
        base.validate_network(spec['weights'][name],mode,width=WIDTH)
    for name in METHODS:
        c = np.array([spec['cuts'][name][policy] for policy in POLICIES])
        if c.shape!=(3,2) or not np.isfinite(c).all() or (c<0.).any() or (np.diff(c,axis=0)<0.).any():
            raise ValueError('invalid thresholds')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--reference',type=Path,default=cache.MODEL)
    a = p.parse_args()
    reference = cache.validate(json.loads(a.reference.read_text()))
    weights = train(base.epoch.study.data(a.root,'fit'),reference)
    cuts = cache.calibrate(base.epoch.study.data(a.root,'cal'),weights,
                           methods=METHODS,observe=observations)
    spec = validate(dict(version=1,weights=weights,cuts=cuts))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
