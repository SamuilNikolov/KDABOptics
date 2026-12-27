"""Calibrate the first mixed-model camera alert on independent timing draws."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import transient_guard as model
from . import transient_cal_trials as calibration
from .age_results import ratio
from .anchor_floor import targets
from .receiver_results import save
from .split_scan_model import first_pass

MODEL = model.MODEL.with_name('transient_interval.json')
METHODS = ('raw','constant','spread','direction','profile','group')


def predictions(rows,ns,spec):
    q = model.api.transport.features(rows,ns)
    z,median = model.score(q,spec['net'])
    ahead,behind = spec['cuts']['worst']['joint']
    hit = (z>ahead)|(z< -behind)
    j = first_pass(hit.astype(float),ns,.5)
    index = np.flatnonzero(j<len(rows))
    end = j[index]
    factor = np.hypot(q['unit'][end],.9*q['speed'][end])
    f = model.api.band.quantiles(q['x'][end],spec['net'])
    quantiles = q['level'][end,None]+factor[:,None]*f
    if not np.allclose(quantiles[:,1],median[end],rtol=0.,atol=1.e-7):
        raise ValueError('different first-crossing estimate')
    return index,end,quantiles


def observations(dataset,spec):
    meta,rows,_,ns = dataset
    index,end,quantiles = predictions(rows,ns,spec)
    truth = targets(meta)
    a,b = model.api.band.targets(truth)
    return dict(index=index,est=quantiles,y=truth['current'][end],verified=truth['verified'][end],
                low=a[end],high=b[end])


def threshold(values):
    if values.ndim!=1 or not np.isfinite(values).all():
        raise ValueError('invalid calibration values')
    rank = int(np.ceil((len(values)+1)*.90))
    if not 1<=rank<=len(values):
        raise ValueError('insufficient calibration')
    return max(0.,float(np.sort(values)[rank-1]))


def scale(est):
    return np.hypot(5.,.5*(est[:,2]-est[:,0]))


def build(root,spec):
    obs = observations(calibration.data(root/'TransientCal','dev'),spec)
    idx,est = obs['index'],obs['est']
    lo,mid,hi = est.T
    z = np.maximum(lo-obs['low'],obs['high']-hi)/scale(est)
    fixed = np.maximum(mid-obs['low'],obs['high']-mid)
    group_index,inv = np.unique(idx//27,return_inverse=True)
    maximum = np.full(len(group_index),-np.inf)
    np.maximum.at(maximum,inv.ravel(),z)
    profile = [threshold(z[idx//3%9==i]) for i in range(9)]
    cuts = dict(constant=threshold(fixed),spread=threshold(z),profile=max(profile),
                direction=[threshold(z[mid>0.]),threshold(z[mid<0.])],group=threshold(maximum))
    return validate(dict(version=1,n=len(z),groups=len(maximum),cuts=cuts))


def validate(spec):
    if spec['version']!=1 or not 0<spec['groups']<=spec['n']:
        raise ValueError('invalid interval specification')
    for k in METHODS[1:]:
        v = np.asarray(spec['cuts'][k],float)
        if v.shape!=((2,) if k=='direction' else ()) or not np.isfinite(v).all() or (v<0.).any():
            raise ValueError('invalid interval allowance')
    return spec


def bounds(est,key,spec):
    if (key not in METHODS or est.ndim!=2 or est.shape[1]!=3 or not np.isfinite(est).all()
            or np.any(np.diff(est,axis=1)<0.)):
        raise ValueError('invalid ordered quantiles or interval method')
    lo,mid,hi = est.T
    if key=='raw':
        return lo,hi
    c = spec['cuts'][key]
    if key=='constant':
        return mid-c,mid+c
    if key=='direction':
        c = np.where(mid>0.,c[0],c[1])
    pad = c*scale(est)
    return lo-pad,hi+pad


def summarize(obs,key,spec,mask):
    idx = obs['index'][mask]
    low,high = bounds(obs['est'][mask],key,spec)
    y,verified = obs['y'][mask],obs['verified'][mask]
    covered = (low<=obs['low'][mask]+1.e-6)&(high>=obs['high'][mask]-1.e-6)
    side = (low>10.).astype(int)-(high< -10.).astype(int)
    correct = verified&(side*y>10.)
    wrong = (side!=0)&~correct
    q = obs['est'][mask,1]
    err = abs(q-y)
    def blocks(v):
        return np.bincount(idx//(12*10*27),v,minlength=10)
    den = blocks(np.ones(len(idx)))
    groups = np.unique(idx//27)
    missed = np.unique(idx[~covered]//27)
    out = dict(issued=len(idx),groups=len(groups),groups_missed=len(missed))
    for name,flag in (('covered',covered),('correct',correct),('wrong',wrong),
                      ('within5',err<=5.),('narrow',high-low<=20.)):
        out[name] = int(flag.sum())
        out[name+'_pct'],out[name+'_se'] = ratio(blocks(flag),den)
    out['width_m'],out['width_se'] = ratio(blocks(high-low),100.*den)
    out['mae_m'],out['mae_se'] = ratio(blocks(err),100.*den)
    return out


def results(root,screen,spec):
    for panel in ('cross','stress','api','ramp','small','transfer','dynamic','cancel'):
        obs = observations(model.dataset(root,panel),screen)
        median = obs['est'][:,1]
        for key in METHODS:
            for name,mask in (('all',np.ones(len(median),bool)),('ahead',median>0.),
                              ('behind',median<0.)):
                yield dict(panel=panel,method=key,subset=name,**summarize(obs,key,spec,mask))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    screen = model.validate(json.loads(model.MODEL.read_text()))
    if a.train:
        fit = build(a.root,screen)
        with a.model.open('x',encoding='utf8',newline='\n') as f:
            json.dump(fit,f,allow_nan=False,separators=(',',':'))
            f.write('\n')
    save(a.out,results(a.root,screen,validate(json.loads(a.model.read_text()))))
