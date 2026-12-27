"""Stress-test a single camera by checking ray motion and cross-axis residual."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from . import anchor_floor as base
from . import optical_fault_trials as study
from .history_floor import LEVELS,credit,lower,maxima,predict,quantile

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/optical_guard.json'
METHODS = ('recal','normal','fresh','retrained','orthogonal')


def unit(v):
    return v/np.maximum(1.e-8,np.linalg.norm(v,axis=1))[:,None]


def dot(a,b):
    return np.sum(a*b,axis=1)


def optical(rows,q):
    """Use only the current and preceding linked exposures.

    Reconstruct the unit line of sight up to sign by removing the transverse
    velocity component. The reported point resolves the sign. At broadside
    this is ill conditioned, so we withhold motion features there.
    """
    p,v = rows[:,3:6],rows[:,6:9]
    t,axis,g = rows[:,9],rows[:,10:13],rows[:,13]
    along = unit(v)
    point = p+(t-rows[:,2])[:,None]*v
    distance = np.linalg.norm(point,axis=1)
    ray = unit(along-axis*g[:,None])
    ray *= np.where(dot(point,ray)<0.,-1.,1.)[:,None]
    normal = unit(np.cross(along,axis))
    cross = dot(point,normal)/np.hypot(3.,.00035*distance)
    prev = np.maximum(0,np.arange(len(rows))-1)
    dt = t-t[prev]
    valid = q['active'] & (g<.97)
    linked = q['paired'] & valid & valid[prev] & (dt>=.15) & (dt<=3.5)
    observed = distance[:,None]*(ray-ray[prev])
    expected = .5*dt[:,None]*(v+v[prev])
    err = observed-expected
    scale = np.hypot(.7,.0005*distance)
    transverse = np.where(linked,dot(err,axis)/scale,0.)
    lateral = np.where(linked,dot(err,normal)/scale,0.)
    motion = np.linalg.norm(observed,axis=1)
    frozen = linked & (motion<1.e-5)
    return dict(cross=cross,transverse=transverse,lateral=lateral,
                linked=linked,frozen=frozen,distance=distance,ray=ray,lever=g)


def inputs(rows,x,ns):
    q = base.pack(rows,x,ns)
    v = optical(rows,q)
    sign = np.sign(q['centered'])
    cross,s,t = v['cross'],v['transverse'],v['lateral']
    extra = np.column_stack((np.arcsinh(cross),np.arcsinh(abs(cross)),
                             np.arcsinh(sign*cross),v['linked'],v['frozen'],
                             np.arcsinh(sign*s),np.arcsinh(abs(s)),
                             np.arcsinh(sign*t),np.arcsinh(abs(t)),
                             np.arcsinh(v['distance']/1000.)))
    return q,v,dict(retrained=q['joint'],orthogonal=np.column_stack((q['joint'],extra)))


def sources(inputs,original,weights):
    q,v,bank = inputs
    d,budget,scale,active = base.components(q,original['weights'])['joint']
    clean = active & (abs(v['cross'])<=2.5)
    out = dict(recal=(d,budget,scale,active),normal=(d,budget,scale,clean),
               fresh=(d,budget,scale,clean & ~v['frozen']))
    for k,a in bank.items():
        out[k] = d,predict(a,weights[k])*scale,scale,active
    return out


def original():
    raw = base.MODEL.read_bytes().replace(b'\r\n',b'\n')
    return base.validate(json.loads(raw)),sha256(raw).hexdigest()


def build(folder):
    meta,rows,x,ns = study.data(folder,'dev')
    original_spec,digest = original()
    packed = inputs(rows,x,ns)
    q,_,bank = packed
    labels = base.targets(meta)
    ncase = len(study.CASES)
    stop = 24*len(study.clips('train'))*ncase*3
    end = ns[:stop].sum()
    fit = (np.arange(len(rows))<end) & q['active']
    target = (abs(q['centered'])-credit(q['centered'],labels))/q['sigma']
    weights = {k:quantile(a[fit],target[fit]) for k,a in bank.items()}
    cuts = {}
    for k,(d,budget,scale,active) in sources(packed,original_spec,weights).items():
        excess = (abs(d)-budget-credit(d,labels))/scale
        groups = maxima(np.where(active,excess,-np.inf)[end:],ns[stop:],ncase)
        ordered = np.sort(groups)
        cuts[k] = []
        for level in LEVELS:
            rank = int(np.ceil((len(groups)+1)*(1.-level)))
            if rank>len(groups) or not np.isfinite(ordered[rank-1]):
                raise ValueError('insufficient calibration support')
            cuts[k].append(max(0.,float(ordered[rank-1])))
    spec = dict(version=1,source=digest,levels=list(LEVELS),weights=weights,cuts=cuts)
    validate(spec)
    return spec


def validate(spec):
    old,digest = original()
    if spec['version']!=1 or spec['levels']!=list(LEVELS) or spec['source']!=digest:
        raise ValueError('wrong baseline calibration')
    for key,n in (('retrained',32),('orthogonal',42)):
        for label in ('coef','center','sd'):
            v = np.asarray(spec['weights'][key][label],float)
            if (v.shape!=(n+int(label=='coef'),) or not np.isfinite(v).all()
                    or label=='sd' and (v<=0.).any()):
                raise ValueError('invalid regression weights')
    for k in METHODS:
        c = np.asarray(spec['cuts'][k],float)
        if c.shape!=(len(LEVELS),) or not np.isfinite(c).all() or (c<0.).any() or np.any(np.diff(c)>0.):
            raise ValueError('invalid floor cut')
    return old


def freeze(folder,path):
    spec = build(folder)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')
    return spec


def limits(packed,old,spec,j):
    q,v,_ = packed
    parts = sources(packed,old,spec['weights'])
    out = {k:lower(a,spec['cuts'][k][j]) for k,a in parts.items()}
    joint = lower(parts['recal'],old['cuts']['joint'][j])
    out['original'] = joint
    out['veto'] = np.where(parts['fresh'][-1],joint,0.)
    # Fixed sensitivity penalties. These are stress assumptions, not
    # independently measured bounds on pointing or clock errors.
    lever = np.maximum(.075,v['lever'])
    for key,degrees in (('small',.10),('large',.25)):
        allowance = .45*q['speed']+v['distance']*np.sin(np.deg2rad(degrees))/lever
        out[key] = np.sign(joint)*np.maximum(0.,abs(joint)-allowance)
    return out
