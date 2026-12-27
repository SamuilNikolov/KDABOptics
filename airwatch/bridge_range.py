"""Sensitivity to the training range at an unchanged 2.8 s physical trigger."""
import json

import numpy as np

from . import bridge_size as base
from . import bridge_range_trials as broad

MODEL = base.MODEL.with_name('bridge_range.json')
CONTEXT = ('span','count','slope','speed','turn','max_gap')
SLOPES = {'half':.5,'three_quarters':.75,'full':1.}
LEARNED = ('huber','elapsed','median','projected')
SOURCES = ('original','wide','pooled')
METHODS = ('midpoint','flat120','flat200','motion')+tuple(
    name+'_'+key for name in SOURCES for key in (*LEARNED,*SLOPES))


def context(x):
    """Use schedule and velocity only for corrections with a specified response."""
    columns = base.screen.prior.api.transport.COLUMNS
    if x.ndim!=2 or x.shape[1]!=base.band.WIDTH or not np.isfinite(x).all():
        raise ValueError('invalid candidate features')
    view = x.reshape(len(x),len(base.screen.LAGS),len(columns))
    return view[:,:,[columns.index(k) for k in CONTEXT]].reshape(
        len(x),len(CONTEXT)*len(base.screen.LAGS))


def observations(ds,models):
    f = next(f for key,f in base.extract(ds,models) if key=='expanded')
    return f,base.label(f,ds[0])


def merge(a,b):
    """Pool training examples only. Never combine indices from different panels."""
    fields = (('level','speed','midpoint','design','x'),('verified','y'))
    return tuple({k:np.concatenate((x[k],y[k])) for k in keys}
                 for x,y,keys in zip(a,b,fields,strict=True))


def train(f,t):
    y = np.where(t['verified'],t['y'],0.)
    z = context(f['x'])
    fixed = {k:base.huber(z,y-s*f['midpoint']) for k,s in SLOPES.items()}
    return dict(fixed=fixed,free=base.fit(f,t))


def fixed_response(f,w,slope):
    correction = w['coef'][0]+base.band.standardized(context(f['x']),w)@w['coef'][1:]
    return slope*f['midpoint']+correction


def estimates(f,weights):
    out = {}
    for name in SOURCES:
        w = weights[name]
        p,_ = base.estimates(f,w['free'])
        if name=='original':
            out.update({k:p[k] for k in METHODS[:4]})
        for k in LEARNED:
            out[name+'_'+k] = p[k]
        for k,s in SLOPES.items():
            out[name+'_'+k] = fixed_response(f,w['fixed'][k],s)
    return out


def allowances(f,t,weights):
    g,ids = np.unique(f['index']//27,return_inverse=True)
    def widths(point):
        residual = np.maximum(point-t['low'],t['high']-point)
        by_group = np.full(len(g),-np.inf)
        np.maximum.at(by_group,ids.ravel(),residual)
        return dict(fixed=base.threshold(residual),group=base.threshold(by_group))
    return {k:widths(p) for k,p in estimates(f,weights).items()}


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unsupported response model')
    def check(v,shape):
        if np.shape(v)!=shape or not np.isfinite(v).all():
            raise ValueError('invalid response coefficients')
    def linear(w,n):
        check(w['center'],(n,))
        check(w['sd'],(n,))
        check(w['coef'],(n+1,))
        if min(w['sd'])<=0. or w['n']<2:
            raise ValueError('invalid regression scale')
    for name in SOURCES:
        w = spec['weights'][name]
        for k in SLOPES:
            linear(w['fixed'][k],len(CONTEXT)*len(base.screen.LAGS))
        linear(w['free']['reg'],base.WIDTH)
        age = w['free']['age']
        n,h = base.band.WIDTH,base.band.HIDDEN
        check(age['center'],(n,))
        check(age['sd'],(n,))
        if min(age['sd'])<=0.:
            raise ValueError('invalid quantile scale')
        for p,shape in zip(age['params'],((n,h),(h,),(h,3),(3,)),strict=True):
            check(p,shape)
    v = [spec['cuts'][source][key][method] for source in ('original','wide')
         for key in METHODS for method in ('fixed','group')]
    check(v,(4*len(METHODS),))
    if min(v)<0.:
        raise ValueError('invalid allowances')
    return spec


def build(root):
    models = base.detectors()
    def samples(split):
        return [observations(module.data(root,split),models) for module in (base.study,broad)]
    a,b = samples('fit')
    weights = {k:train(*ds) for k,ds in zip(SOURCES,(a,b,merge(a,b)),strict=True)}
    # Calibration uses separate seeds. Histories are never resampled as independent fixes.
    cuts = {k:allowances(*ds,weights) for k,ds in zip(('original','wide'),samples('cal'),strict=True)}
    return validate(dict(version=1,weights=weights,cuts=cuts))


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
