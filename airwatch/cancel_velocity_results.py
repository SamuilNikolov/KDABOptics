"""Matched, history-level evaluation of five-release cancellation screens."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import cancel_velocity as model
from .age_results import ratio
from .receiver_results import save
from .split_scan_model import owners


def measure(ns,truth,end,z,cut):
    if (len(ns)%9 or z.shape!=end.shape or not np.isfinite(z).all()
            or not np.isfinite(cut) or np.any(np.diff(end)<=0)
            or np.any(end<0) or np.any(end>=ns.sum())):
        raise ValueError('invalid release scores')
    idx = owners(ns)[end]
    peak = np.full(len(ns),-np.inf)
    np.maximum.at(peak,idx,z)
    peak = peak.reshape(-1,9)
    first = np.full(len(ns),int(ns.sum()),int)
    hit = z>cut
    np.minimum.at(first,idx[hit],end[hit])
    first = first.reshape(-1,9)
    issued = first<ns.sum()
    control = issued[:,::3].any(1)
    def flag(values):
        return np.r_[values,False][first[:,4]]
    active = flag(truth['current']>0.)
    valid = active&flag(truth['verified'])
    supported = valid&~control
    def win(k):
        a,b = peak[:,4],peak[:,k]
        return (a>b)+.5*(a==b)
    return dict(available=np.isfinite(peak[:,4]),control=control,control0=issued[:,0],
                control9=issued[:,3],control18=issued[:,6],issued=issued[:,4],
                early=issued[:,4]&~active,valid=valid,supported=supported,
                by6=supported&flag(truth['lag']<=6.),behind=issued[:,5],
                rank0=win(0),rank9=win(3),rank_behind=win(5))


def summarize(values,base):
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    row = dict(histories=len(values['issued']))
    denom = blocks(np.ones_like(values['issued']))
    for k,x in values.items():
        if not k.startswith('rank'):
            row[k] = int(x.sum())
        row[k+'_pct'],row[k+'_se'] = ratio(blocks(x),denom)
        if k in ('supported','control','by6'):
            row[k+'_vs_kink_pp'],row[k+'_vs_kink_se'] = ratio(blocks(x)-blocks(base[k]),denom)
    return row


def results(root,spec):
    model.validate(spec)
    ds = model.held.data(root/'AgeCancel','test')
    n = len(ds[-1])//27
    ns,truth,end,x = model.data(model.subset(ds,0,n))
    scores = dict(model.predict(x,spec['weights']))
    for k,alpha in enumerate(model.ALPHAS):
        ref = measure(ns,truth,end,scores['kink'],spec['cuts']['kink'][k])
        for key,z in scores.items():
            cut = spec['cuts'][key][k]
            stats = measure(ns,truth,end,z,cut)
            yield dict(target=alpha,method=key,cut=cut,**summarize(stats,ref))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root/'CancelFit',a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
