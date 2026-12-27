"""Cache-aware training and control calibration on camera plus three 1 Hz API releases."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_triple as base

MODEL = base.MODEL.with_name('image_cache.json')
CASES = ('original','pair','position','unique_pair','unique_position',
         'deep','unique_deep','hold','skew','reverse')
NARROW = CASES[:5]
BROAD = CASES[:8]
NETWORKS = ('history','narrow','broad','auxiliary')
METHODS = (*NETWORKS,'quiet4','quiet8','consensus')
POLICIES = ('original','one','several')
SEEDS = dict(fit=880000,cal=881000,test=884000,context=885000,local=886000)


def settings(n,split):
    """One schedule per clip-seed shared across nine cases, all signs and interventions."""
    if split not in SEEDS or n%9:
        raise ValueError('bad schedule')
    u = np.random.default_rng(SEEDS[split]+913).random((n//9,7))
    return np.repeat(u,9,axis=0).T


def variant(ds,name,split):
    """Substitute a past payload while retaining the API and release epochs."""
    if name not in (*CASES,'train_one','train_many'):
        raise ValueError('unknown substitution')
    lens,ns,c,r = ds
    idx = np.repeat(np.arange(len(ns)),ns)
    u,v,d,f,k,m,q = settings(len(ns),split)
    if name in ('train_one','train_many'):
        options = NARROW if name=='train_one' else BROAD
        types = np.array(('original','original',*options))[np.floor(k*(len(options)+2)).astype(int)]
    else:
        types = np.full(len(ns),name)
    kind = types[idx]
    t = r[:,0]
    start = (2.+u*7.)[idx]
    end = start+(2.5+v*6.)[idx]
    inside = (t>=start)&(t<end)&(kind!='original')
    depth = np.where(np.isin(kind,('deep','unique_deep','skew','reverse')),2+(d[idx]>.5),1)
    depth = np.where(kind=='hold',100,depth)
    number = np.arange(len(idx))
    first = (np.cumsum(ns,dtype=np.int64)-ns)[idx]
    source = np.maximum(first,number-np.where(inside,depth,0))
    # A normal cache never rewinds. The separate reverse stress test can.
    source = np.where(kind=='reverse',source,np.maximum.accumulate(source))
    if (source>number).any() or not np.array_equal(idx[source],idx):
        raise AssertionError('noncausal cache')
    x = r[source].copy()
    x[:,:2] = r[:,:2]
    newer = np.isin(kind,('position','unique_position','skew'))|(
        np.isin(kind,('deep','unique_deep','hold','reverse'))&(f[idx]<.5))
    x[newer,5:8] = r[newer,5:8]
    # A separate stress adds velocity bias after cache substitution.
    skew = (kind=='skew')&inside
    if skew.any():
        velocity = x[skew,5:8]
        amount = (2.+2.*m[idx]) * np.where(q[idx]>.5,1.,-1.) * np.clip((t-start)/2.,0.,1.)
        x[skew,5:8] += amount[skew,None]*velocity/np.maximum(
            1.,np.linalg.norm(velocity,axis=1,keepdims=True))
    suppress = np.isin(kind,('unique_pair','unique_position','unique_deep'))
    if suppress.any():
        def retain(s):
            point = x[:,2:5]+s*x[:,16:19]
            prev = np.maximum(0,number-1)
            return ~suppress|(number==first)|np.any(point!=point[prev],axis=1)
        keep = retain(0.)
        if not all(np.array_equal(keep,retain(s)) for s in base.ARM):
            raise ValueError('unmatched duplicate schedules')
        ns = np.bincount(idx[keep],minlength=len(ns))
        x = x[keep]
    return lens,ns,c,x


def since_repeat(idx,point,release):
    """Causal exact-position repeat test. Do not carry across episode boundaries."""
    j = np.arange(len(idx))
    prev = np.maximum(j-1,0)
    same = (j>0)&(idx==idx[prev])&np.all(point==point[prev],axis=1)
    last = np.maximum.accumulate(np.where(same,j,-1))
    i = np.maximum(0,last)
    return np.where((last>=0)&(idx[i]==idx),release-release[i],np.inf)


def evidence(x,elapsed,weights):
    scores = {name:base.infer(x,weights[name]) for name in NETWORKS}
    old,point = scores['history']
    for seconds in (4,8):
        scores[f'quiet{seconds}'] = np.where(elapsed[:,None]>=seconds,old,0.),point
    a,b = scores['broad'],scores['auxiliary']
    scores['consensus'] = np.minimum(a[0],b[0]),.5*(a[1]+b[1])
    return scores


def observations(ds,weights,signs=base.epoch.SIGNS):
    r = ds[3]
    for sign,(idx,ok,x,labels,y) in zip(signs,base.arms(ds,signs),strict=True):
        elapsed = since_repeat(idx,r[:,2:5]+sign*r[:,16:19],r[:,0])
        yield idx,ok,evidence(x[ok],elapsed[ok],weights),labels,y


def batches(ds,spec,policy):
    for idx,ok,scores,labels,y in observations(ds,spec['weights']):
        screens = {key:base.select(ok,*pair,spec['cuts'][key][policy]) for key,pair in scores.items()}
        yield idx,None,screens,labels,y


def calibrate(ds,weights,*,methods=METHODS,observe=observations):
    n = len(ds[1])
    maxima = {name:np.zeros((n,2)) for name in methods}
    cuts = {name:{} for name in methods}
    milestones = dict(original='original',unique_position='one',hold='several')
    for case in BROAD:
        sample = variant(ds,case,'cal')
        idx,ok,scores,_,_ = next(observe(sample,weights,(0.,)))
        for key,(score,_) in scores.items():
            np.maximum.at(maxima[key],idx[ok],score)
            if case in milestones:
                cuts[key][milestones[case]] = [
                    base.epoch.previous.cut(x,1,.0005) for x in maxima[key].T]
    return cuts


def train(ds,reference):
    w = dict(history=reference['weights']['history'])
    for name,method in (('train_one','narrow'),('train_many','broad')):
        ex = base.examples(variant(ds,name,'fit'))
        w[method] = base.fit(ex,'history')
        print(method,w[method]['counts'],flush=True)
        if method=='broad':
            w['auxiliary'] = base.fit(ex,'auxiliary')
            print('auxiliary',w['auxiliary']['counts'],flush=True)
    return w


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unknown cache study')
    for name in NETWORKS:
        w = spec['weights'][name]
        base.validate_network(w,'auxiliary' if name=='auxiliary' else 'history')
    for name in METHODS:
        c = np.asarray([spec['cuts'][name][k] for k in POLICIES])
        if c.shape!=(3,2) or not np.isfinite(c).all() or (c<0.).any() or (np.diff(c,axis=0)<0.).any():
            raise ValueError('invalid cache thresholds')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--reference',type=Path,default=base.MODEL)
    a = p.parse_args()
    reference = base.validate(json.loads(a.reference.read_text()))
    weights = train(base.epoch.study.data(a.root,'fit'),reference)
    cuts = calibrate(base.epoch.study.data(a.root,'cal'),weights)
    if not np.allclose(cuts['history']['original'],reference['cuts']['history']['strict'],
                       rtol=0.,atol=1.e-10):
        raise ValueError('baseline changed')
    spec = validate(dict(version=1,weights=weights,cuts=cuts))
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
