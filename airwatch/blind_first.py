"""Empirical intervals for the first untimed camera-backed claim, including failures."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import blind_direction_results as study
from .age_results import ratio
from .receiver_results import save
from .split_scan_model import first_pass

band = study.m.band
PANELS = dict(transfer=(band.transfer,'UntimedRange'),dynamic=(study.m.changing,'UntimedChange'))
METHODS = ('pair','median','speed','conditional','stratified')
MODEL = band.MODEL.with_name('blind_first.json')


def first(q,ns,labels):
    spec = band.base.validate(json.loads(band.base.MODEL.read_text()))
    weights = band.validate(json.loads(band.MODEL.read_text()))['weights']
    d = next(v for k,v,_ in band.base.limits(q['base'],spec,0) if k=='fit_pair')
    i = first_pass(abs(d),ns,10.)
    keep = i<len(d)
    j = i[keep]
    if not q['active'][j].all():
        raise ValueError('unavailable optical evidence')
    left,right = band.targets(labels)
    prediction = q['pair'][j,None]+q['unit'][j,None]*band.quantiles(q['features'][j],weights['net'])
    # Keep signed intervals unconstrained so they can include zero or the opposite sign.
    return dict(indices=np.flatnonzero(keep),low=left[j],high=right[j],
                actual=labels['current'][j],verified=labels['verified'][j],
                pair=q['pair'][j],unit=q['unit'][j],speed=q['base']['speed'][j],
                floor=d[j],prediction=prediction)


def parts(obs,key):
    lo,mid,hi = obs['prediction'].T
    constant = np.ones(len(lo))
    cell = np.zeros(len(lo),int)
    if key=='pair':
        mid = obs['pair']
    if key in ('pair','median','speed'):
        return mid,mid,mid,obs['unit'] if key=='speed' else constant,cell
    if key=='stratified':
        cell = (obs['speed']>=45.).astype(int)*2+(obs['floor']>0.)
    elif key!='conditional':
        raise ValueError('unknown interval method')
    return lo,mid,hi,np.hypot(5.,.5*(hi-lo)),cell


def nonconformity(obs,part):
    lo,_,hi,scale,_ = part
    return np.maximum(lo-obs['low'],obs['high']-hi)/scale


def threshold(z):
    if z.ndim!=1 or len(z)<10 or not np.isfinite(z).all():
        raise ValueError('not enough data to estimate a boundary')
    rank = int(np.ceil(.90*(len(z)+1)))
    return float(np.sort(z)[rank-1])


def calibrate(data):
    model = {}
    for key in METHODS:
        part = parts(data,key)
        z = nonconformity(data,part)
        n = 4 if key=='stratified' else 1
        model[key] = [max(0.,threshold(z[part[-1]==k])) for k in range(n)]
    return model


def intervals(obs,key,cuts):
    lo,mid,hi,s,cell = parts(obs,key)
    w = np.asarray(cuts[key],float)
    if (w.shape!=(4 if key=='stratified' else 1,) or (w<0.).any()
            or not np.isfinite(w).all()):
        raise ValueError('invalid width')
    return lo-s*w[cell],mid,hi+s*w[cell]


def extract(root,panel,split):
    source,folder = PANELS[panel]
    meta,rows,x,ns = source.data(root/folder,split)
    return first(band.inputs(rows,x,ns),ns,band.base.targets(meta))


def report(obs,key,cuts,mask):
    lo,p,hi = intervals(obs,key,cuts)
    width = hi-lo
    covered = (lo<=obs['low']+1.e-6)&(hi>=obs['high']-1.e-6)
    error = abs(p-obs['actual'])
    pair = abs(obs['pair']-obs['actual'])
    # Preserve every clip, profile and direction for a timing seed in one block.
    block = obs['indices']//(12*10*9*3)
    def group(v):
        return np.bincount(block,v*mask,minlength=10)
    denom = group(np.ones(len(p)))
    if not denom.sum():
        raise ValueError('no issued statements in selection')
    def avg(v):
        return round(float(v[mask].mean()),4)
    def share(v):
        return ratio(group(v),denom)
    narrow = width<=20.
    decisive = (lo>10.)|(hi< -10.)
    pct,se = share(covered)
    saved,saved_se = ratio(group(pair-error),100.*denom)
    return dict(issued=int(mask.sum()),covered=int((covered&mask).sum()),
                coverage_pct=pct,coverage_se=se,mean_width_m=avg(width),
                median_width_m=round(float(np.median(width[mask])),4),
                mae_m=avg(error),saved_m=saved,saved_se=saved_se,
                narrow=int((mask&narrow).sum()),narrow_missed=int((mask&narrow&~covered).sum()),
                decisive=int((mask&decisive).sum()),
                decisive_missed=int((mask&decisive&~covered).sum()),
                unverified=int((mask&~obs['verified']).sum()),
                quiet_truth=int((mask&(obs['actual']==0.)).sum()))


def freeze(root,path):
    tables = {panel:calibrate(extract(root,panel,'dev')) for panel in PANELS}
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(tables,f,allow_nan=False,indent=2)
        f.write('\n')


def results(root,tables):
    for panel in PANELS:
        obs = extract(root,panel,'test')
        case = obs['indices']//3%9
        subsets = dict(all=np.ones(len(case),bool))
        for idx,label in enumerate(band.transfer.DELAYS if panel=='transfer' else study.m.changing.SHAPES):
            subsets[label] = case//3==idx
        for mode,cuts in tables.items():
            for key in METHODS:
                for label,mask in subsets.items():
                    yield dict(panel=panel,subset=label,calibration=mode,method=key,
                               cut='|'.join(format(value,'.9g') for value in cuts[key]),
                               **report(obs,key,cuts,mask))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
