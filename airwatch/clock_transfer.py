"""Counterfactual training for uncertain velocity timing on a frozen first alert."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import clock_transfer_trials as study
from . import review_watch as watch

delay = watch.delay
MODEL = delay.MODEL.with_name('clock_transfer.json')
HIDDEN = 32
WIDTH = delay.screen.WIDTH
SOURCES = ('together','separate','alternate','pooled','paired','strong','compact')
BUDGETS = watch.BUDGETS
METHODS = ('original',*SOURCES)


def examples(ds,detectors):
    f,t = delay.previous.observations(ds,detectors)
    row = ds[1][f['end']]
    return dict(x=f['design'][:,:WIDTH],speed=f['speed'],level=f['level'],index=f['index'],
                y=np.where(t['verified'],t['y'],0.),verified=t['verified'],
                signature=row[:,[2,3,4,5,9]])


def pairs(a,b):
    # Match the same trial, arm, API epoch, camera-relative position and exposure.
    # Never use the matching key as a predictor.
    _,i,j = np.intersect1d(a['index'],b['index'],return_indices=True)
    same = (a['signature'][i]==b['signature'][j]).all(1)
    same &= a['verified'][i]&b['verified'][j]
    if not np.array_equal(a['y'][i[same]],b['y'][j[same]]):
        raise ValueError('different shift at aligned fix')
    return i[same],j[same]


def sample(a,b,source):
    if source not in SOURCES:
        raise ValueError('invalid timing source')
    n = len(a['index'])
    i,j = pairs(a,b)
    # Select a whole clip-seed (all 9 conditions and 3 arms) from one clock.
    keep = np.random.default_rng(3124).integers(0,2,size=80*14)
    def mask(r,choice):
        if source=='alternate':
            return keep[r['index']//27]==choice
        accept = source not in ('together','separate') or source==('together','separate')[choice]
        return np.full(len(r['index']),accept)
    data = {k:np.concatenate((a[k][mask(a,0)],b[k][mask(b,1)]))
            for k in ('x','level','speed','y')}
    if source=='compact':
        data['x'][:,delay.screen.BASE:] = 0.
    link = (i,j+n) if source in ('paired','strong') else (i[:0],j[:0])
    return data,link


def normalized(x,w):
    z = np.clip((x-w['center'])/w['sd'],-5.,5.)
    if w['compact']:
        z[:,delay.screen.BASE:] = 0.
    return z


def pair_gradient(logit,amount):
    """Derivative for matched pairs, with robust loss on the signed metre gap."""
    dz = logit[:,0]-logit[:,1]
    da = amount[:,0]-amount[:,1]
    return np.column_stack((.12*dz/np.hypot(1.,dz),.7*da/np.hypot(.25,da)))


def fit(a,b,source):
    data,(left,right) = sample(a,b,source)
    x,speed,level,y = (data[k] for k in ('x','speed','level','y'))
    strength = dict(paired=1.,strong=4.).get(source,0.)
    if strength and not len(left):
        raise ValueError('expected matched examples')
    w = dict(center=x.mean(0).tolist(),sd=np.maximum(.05,x.std(0)).tolist(),
             compact=source=='compact',n=len(y),pairs=len(left))
    z = normalized(x,w)
    ok = y< -10.
    rng = np.random.default_rng(9031)
    p = [rng.normal(0.,1./np.sqrt(WIDTH),(WIDTH,HIDDEN)),np.zeros(HIDDEN),
         rng.normal(0.,.04,(HIDDEN,2)),np.array([0.,2.])]
    mom,var = [[np.zeros_like(a) for a in p] for _ in range(2)]
    iteration = 0
    # Keep the same initialization, batch order and pair draws at all strengths.
    for epoch in range(32):
        order = rng.permutation(len(y))
        prng = np.random.default_rng(53+epoch)
        for start in range(0,len(y),384):
            idx = order[start:start+384]
            count = len(idx)
            if strength:
                chosen = prng.integers(0,len(left),size=96)
                idx = np.r_[idx,left[chosen],right[chosen]]
            batch = z[idx]
            h = np.tanh(batch@p[0]+p[1])
            logits,seconds = (h@p[2]+p[3]).T
            amount = (level[idx]+speed[idx]*seconds)/40.
            err = amount-y[idx]/40.
            grad = np.zeros((len(idx),2))
            grad[:count,0] = (1./(1.+np.exp(-logits[:count].clip(-35.,35.)))-ok[idx[:count]])/count
            grad[:count,1] = .7*err[:count]/np.hypot(.2,err[:count])/count
            if strength:
                g = pair_gradient(logits[count:].reshape(2,-1).T,amount[count:].reshape(2,-1).T)
                grad[count:] = np.vstack((g,-g))*strength/len(g)
            grad[:,1] *= speed[idx]/40.
            dh = (grad@p[2].T)*(1.-h*h)
            iteration += 1
            for k,g in enumerate((batch.T@dh,dh.sum(0),h.T@grad,grad.sum(0))):
                if k in (0,2):
                    g += 1.e-4*p[k]
                mom[k] = .9*mom[k]+.1*g
                var[k] = .999*var[k]+.001*g*g
                p[k] -= .003*(mom[k]/(1.-.9**iteration))/(np.sqrt(var[k]/(1.-.999**iteration))+1.e-8)
    w['params'] = [u.tolist() for u in p]
    return w


def predict(f,w):
    a,b,c,d = map(np.asarray,w['params'])
    x = normalized(f['design'][:,:WIDTH],w)
    logit,seconds = (np.tanh(x@a+b)@c+d).T
    return np.logaddexp(0.,logit),f['level']+seconds*f['speed']


def alternatives(f,weights,baseline):
    scores,points = delay.predict(f,baseline['fit'])
    yield 'original',scores['motion'],points['elapsed']
    for method,w in weights.items():
        yield method,*predict(f,w)


def span(f,prior,old):
    p = delay.previous.estimates(f,prior['weights'])
    hi = next(b for k,a,b in watch.mix.intervals(f,p,prior,old) if k=='envelope')
    return hi< -10.


def build(root):
    _,baseline,prior,old,detectors = watch.models()
    a,b = [examples(m.data(root,'fit'),detectors) for m in (study.previous,study)]
    weights = {}
    for method in SOURCES:
        w = fit(a,b,method)
        weights[method] = w
        print(method,w['n'],w['pairs'],flush=True)
    cuts = {}
    for panel in watch.controls.SETS:
        ds = watch.controls.data(root,panel)
        f = next(v for key,v in delay.base.extract(ds,detectors) if key=='expanded')
        allowed = span(f,prior,old)
        for name,score,point in alternatives(f,weights,baseline):
            v = np.zeros(len(f['issued']))
            v[f['index']] = np.where(allowed,score,0.)
            cuts.setdefault(name,{})[panel] = {k:delay.cut(v,*delay.BUDGETS[k]) for k in BUDGETS}
    return validate(dict(version=1,weights=weights,cuts=cuts))


def validate(spec):
    def check(x,shape):
        if np.shape(x)!=shape or not np.isfinite(x).all():
            raise ValueError('invalid clock transfer weights')
    if (spec['version']!=1 or set(spec['weights'])!=set(SOURCES)
            or set(spec['cuts'])!=set(METHODS)):
        raise ValueError('unsupported timing model')
    for method,w in spec['weights'].items():
        for k in ('center','sd'):
            check(w[k],(WIDTH,))
        if min(w['sd'])<=0. or w['compact']!=(method=='compact'):
            raise ValueError('wrong input normalization')
        for a,shape in zip(w['params'],((WIDTH,HIDDEN),(HIDDEN,),(HIDDEN,2),(2,)),strict=True):
            check(a,shape)
    for c in spec['cuts'].values():
        for panel in watch.controls.SETS:
            q = [c[panel][k] for k in BUDGETS]
            check(q,(2,))
            if q[0]<q[1] or q[1]<0.:
                raise ValueError('invalid cutoffs')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    spec = build(a.root)
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
