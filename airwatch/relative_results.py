"""History-level outcomes and paired uncertainty for relative position clocks."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import relative_clock as model
from . import relative_trials as study
from .age_results import ratio
from .anchor_floor import targets
from .receiver_results import save
from .split_scan_model import owners


def first(ns,truth,end,z,d,cut):
    if (len(ns)%27 or len(z)!=len(end) or z.shape!=d.shape or not np.isfinite([z,d]).all()
            or np.any(np.diff(end)<=0) or np.any(end<0) or np.any(end>=ns.sum())
            or not np.isfinite(cut)):
        raise ValueError('invalid candidate stream')
    idx = owners(ns)[end]
    j = np.full(len(ns),len(end),int)
    mask = z>cut
    np.minimum.at(j,idx[mask],np.flatnonzero(mask))
    def take(v):
        return np.r_[v,0][j].reshape(-1,9,3)[:,:,1:]
    issued = (j<len(end)).reshape(-1,9,3)
    control = issued[:,:,:1]
    all_control = control.any(1,keepdims=True)
    y = take(truth['current'][end])
    after = take(truth['lag'][end])
    point = take(d)
    good = (np.sign(point)*y>10.)&(take(truth['verified'][end])>0.)
    supported = good&~control
    abs_error = abs(y-point)
    return dict(control=np.repeat(control,2,axis=2),issued=issued[:,:,1:],
                early=issued[:,:,1:]&(after<0.),quiet=issued[:,:,1:]&(abs(y)<=10.),
                opposite=point*y<0.,correct=good,supported=supported,
                by6=supported&(after<=6.),within5=supported&(abs_error<=5.),
                group_clean=good&~all_control,abs_error=supported*abs_error)


def selections(panel,detail):
    yield 'all',slice(None)
    if panel=='cancel':
        yield 'aligned',4
        if detail:
            for i,(delay,offset) in enumerate(study.held.CASES):
                if i!=4:
                    yield f'age{delay}_offset{offset}',i
    elif detail:
        m,_ = study.study(panel,'test')
        for i,case in enumerate(m.CASES):
            yield case if isinstance(case,str) else '_'.join(case),i


def report(values,reference,part,sign):
    def blocks(v):
        return v.reshape(10,-1).sum(1)
    def select(data,key):
        return data[key][:,part,sign]
    denom = blocks(np.ones_like(select(values,'issued')))
    row = dict(histories=int(denom.sum()))
    for k in values:
        x = select(values,k)
        if k=='abs_error':
            row['supported_mae_m'],row['supported_mae_se'] = ratio(
                blocks(x),100.*blocks(select(values,'supported')))
            continue
        row[k] = int(x.sum())
        if k in ('control','supported','within5','by6'):
            row[k+'_pct'],row[k+'_se'] = ratio(blocks(x),denom)
            diff = blocks(x)-blocks(select(reference,k))
            row[k+'_paired_pp'],row[k+'_paired_se'] = ratio(diff,denom)
    # Count groups with a control hit across all nine scenarios, once each.
    row['control_groups'] = int(values['control'][:,:,0].any(1).sum())
    return row


def score(panel,meta,rows,ns,tags,spec,clock):
    labels = targets(meta)
    streams = dict((key,(end,z,d)) for key,end,z,d in model.streams(
        rows,ns,tags,spec['weights']))
    for label,cuts in spec['cuts'].items():
        ref = first(ns,labels,*streams['paired'],cuts['paired'])
        for method,source in streams.items():
            values = first(ns,labels,*source,cuts[method])
            detail = clock=='standard' and label=='nominal'
            for subset,part in selections(panel,detail):
                for i,sign in enumerate(('ahead','behind')):
                    yield dict(panel=panel,clock=clock,calibration=label,method=method,
                               subset=subset,sign=sign,**report(values,ref,part,i))


def results(root,spec):
    model.validate(spec)
    for panel in study.PANELS:
        meta,rows,ns,tags = study.read(root,panel,'test')
        for j,clock in enumerate(study.CLOCKS):
            yield from score(panel,meta,rows,ns,tags[:,j],spec,clock)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
