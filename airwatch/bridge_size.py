"""Signed amount estimates on identical first backward alerts. No new trigger."""
import json

import numpy as np

from . import backward_model as screen
from . import bridge_size_trials as study
from . import blind_band as band
from .aid_distance import huber
from .anchor_floor import targets
from .split_scan_model import first_pass
from .transient_interval import threshold

MODEL = screen.MODEL.with_name('bridge_size.json')
POLICIES = ('standard','expanded','guard')
METHODS = ('midpoint','edge','flat120','flat200','motion','huber','elapsed','median','projected')
BANDS = ('fixed','scaled','group','physical')
WIDTH = screen.WIDTH+8


def detectors():
    return (screen.validate(json.loads(screen.MODEL.read_text())),
            screen.prior.validate(json.loads(screen.prior.MODEL.read_text())))


def settings(policy):
    if policy not in POLICIES:
        raise ValueError('unknown trigger')
    return ('mixed' if policy=='guard' else 'short',
            'standard' if policy=='standard' else 'expanded',
            'constrained' if policy=='guard' else 'bridge',
            1.8 if policy=='standard' else 2.8)


def backward(q,score,policy,detector):
    name,budget,method,cap = settings(policy)
    speed = q['speed']
    margin = -q['level']-cap*speed-10.
    if method=='bridge':
        scale = np.hypot(4.,np.hypot(.14*speed,1.8*q['span']))
        score = np.minimum(margin/q['unit'],(-q['step']-cap*speed-10.)/scale)
    cut = detector['cuts'][name][budget][method]
    return q['valid']&(margin>0.)&(score>cut)


def features(q,motion,cap):
    # A uniform hidden age gives a segment of feasible corrections at the
    # estimated speed. Optical uncertainty is treated separately below.
    level,speed,step = q['level'],q['speed'],q['step']
    edge = level+cap*speed
    midpoint = .5*(level+edge)
    extra = np.column_stack((level,edge,step,level-step,speed,q['unit'],motion,
                             motion-midpoint))
    return dict(level=level,edge=edge,midpoint=midpoint,unit=q['unit'],speed=speed,
                motion=motion,x=q['x'],extra=extra)


def extract(ds,models):
    """Lock the first direction and epoch before looking at scoring metadata."""
    meta,rows,_,ns = ds
    detector,reference = models
    q = screen.prior.api.transport.features(rows,ns)
    x = screen.motion(rows,q)
    score,motion = screen.infer(x,detector['weights']['mixed']['motion'])
    ahead,_ = screen.front(q,reference)
    for policy in POLICIES:
        behind = backward(q,score,policy,detector)
        j = first_pass((ahead|behind).astype(float),ns,.5)
        side = np.r_[behind,False][j]
        index = np.flatnonzero(side)
        end = j[index]
        f = features({k:v[end] for k,v in q.items()},motion[end],settings(policy)[-1])
        f['design'] = np.column_stack((x[end],f['extra']))
        f.update(index=index,end=end,issued=j<len(rows))
        yield policy,f


def label(f,meta):
    truth = targets(meta)
    y = truth['current'][f['end']]
    verified = truth['verified'][f['end']]
    return dict(y=y,verified=verified,low=np.where(verified,y,np.minimum(y,0.)),
                high=np.where(verified,y,np.maximum(y,0.)))


def fit(f,t):
    # Unverified observations have no attributable signed displacement.
    y = np.where(t['verified'],t['y'],0.)
    return dict(reg=huber(f['design'],y-f['midpoint']),
                age=band.fit_net(f['x'],(y-f['level'])/f['speed']))


def estimates(f,w):
    lo,hi = f['level'],f['edge']
    mid = f['midpoint']
    reg = w['reg']
    point = mid+reg['coef'][0]+band.standardized(f['design'],reg)@reg['coef'][1:]
    elapsed = lo[:,None]+f['speed'][:,None]*band.quantiles(f['x'],w['age'])
    median = np.median(np.stack([f['motion'],point,elapsed[:,1]]),axis=0)
    # A sensitivity experiment with two assumed upper sizes. If even the
    # closest edge exceeds the size prior, return that edge.
    def flat(limit):
        return .5*(np.minimum(hi,np.maximum(-limit,lo))+hi)
    points = dict(midpoint=mid,edge=hi,flat120=flat(120.),flat200=flat(200.),
                  motion=f['motion'],huber=point,elapsed=elapsed[:,1],median=median,
                  projected=np.clip(median,lo,hi))
    width = np.hypot(f['unit'],.5*(elapsed[:,2]-elapsed[:,0]))
    return points,width


def calibrate(f,t,w):
    points,width = estimates(f,w)
    _,inv = np.unique(f['index']//27,return_inverse=True)
    def excess(lo,hi):
        return np.maximum(lo-t['low'],t['high']-hi)
    def group(z):
        high = np.full(int(inv.max())+1,-np.inf)
        np.maximum.at(high,inv.ravel(),z)
        return threshold(high)
    cuts = {}
    for name,p in points.items():
        d = excess(p,p)
        cuts[name] = dict(fixed=threshold(d),scaled=threshold(d/width),group=group(d/width))
    physical = threshold(excess(f['level'],f['edge'])/f['unit'])
    return dict(cuts=cuts,physical=physical,n=len(width),groups=int(inv.max())+1)


def intervals(f,key,point,width,c):
    for name in BANDS:
        if name=='physical':
            pad = f['unit']*c['physical']
            yield name,f['level']-pad,f['edge']+pad
        else:
            pad = c['cuts'][key][name]*(1. if name=='fixed' else width)
            yield name,point-pad,point+pad


def envelope(f,point,width,c):
    """Include both the learned group allowance and the calibrated physical span."""
    bands = {k:(a,b) for k,a,b in intervals(f,'projected',point,width,c)}
    a,b = bands['physical']
    u,v = bands['group']
    return np.minimum(a,u),np.maximum(b,v)


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unsupported first-alert model')
    def check(value,shape):
        x = np.asarray(value,float)
        if x.shape!=shape or not np.isfinite(x).all():
            raise ValueError('invalid first-alert weights')
    for policy in POLICIES:
        w,c = spec['fit'][policy],spec['calibration'][policy]
        for key,n in (('reg',WIDTH),('age',band.WIDTH)):
            for k in ('center','sd'):
                check(w[key][k],(n,))
            if min(w[key]['sd'])<=0. or w[key]['n']<2:
                raise ValueError('invalid normalization')
        check(w['reg']['coef'],(WIDTH+1,))
        shapes = ((band.WIDTH,band.HIDDEN),(band.HIDDEN,),(band.HIDDEN,3),(3,))
        for value,shape in zip(w['age']['params'],shapes,strict=True):
            check(value,shape)
        cuts = [c['cuts'][k][m] for k in METHODS for m in BANDS[:-1]]+[c['physical']]
        check(cuts,(3*len(METHODS)+1,))
        if min(cuts)<0. or not 1<=c['groups']<=c['n']:
            raise ValueError('invalid first-alert interval')
    return spec


def build(root,models):
    ds = study.data(root,'fit')
    weights = {k:fit(f,label(f,ds[0])) for k,f in extract(ds,models)}
    ds = study.data(root,'cal')
    calibration = {k:calibrate(f,label(f,ds[0]),weights[k]) for k,f in extract(ds,models)}
    return validate(dict(version=1,fit=weights,calibration=calibration))


def freeze(root,path):
    spec = build(root,detectors())
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
