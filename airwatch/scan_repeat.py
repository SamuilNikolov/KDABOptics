"""Test whether repeating a candidate on a separate release helps at 1 Hz."""
import argparse
from pathlib import Path

import numpy as np

from .receiver_results import save
from .split_scan import FIELDS
from .split_scan_model import LEVELS,train,gather,scores,first_pass,owners
from .split_scan_results import evaluate,summary
from .split_scan_trials import META

BASE = ('one','both','kinematic','camera','hit','blend')


def confirm(x,lengths,intervals,bank):
    """Use an earlier compatible candidate within 2.25 s of the current one.

    The clock input is the inter-release interval. Same-release alternatives
    cannot confirm each other. Every candidate uses only earlier scores.
    """
    idx = owners(lengths)
    if (len(x)!=len(idx) or intervals.shape!=(len(idx),) or not np.isfinite(intervals).all()
            or np.any(intervals<0.)):
        raise ValueError('bad release sequence')
    t = intervals.astype(float).cumsum()
    d = x[:,FIELDS.index('distance')].astype(float)
    sigma = x[:,FIELDS.index('sigma')].astype(float)
    out = {m:np.full(len(idx),-np.inf) for m in bank}
    for lag in range(1,int(max(lengths,default=0))):
        dt = t[lag:]-t[:-lag]
        tol = np.maximum(5.,1.5*np.hypot(sigma[lag:],sigma[:-lag]))
        ok = ((idx[lag:]==idx[:-lag]) & (dt>=.15) & (dt<=2.25)
              & (d[lag:]*d[:-lag]>0.) & (abs(d[lag:]-d[:-lag])<=tol))
        if ok.any():
            now = np.flatnonzero(ok)+lag
            for m,s in bank.items():
                out[m][now] = np.maximum(out[m][now],np.minimum(s[now],s[now-lag]))
    return out


def proposals(a,lengths,weights):
    x = a[:,len(META):]
    bank = scores(x,weights)
    current = {m:bank[m] for m in BASE}
    # The stored delay has a common, unknown origin per history. Cancel
    # that origin before making it available to any screen.
    idx = owners(lengths)
    times = a[:,META.index('decision')].astype(float)
    intervals = np.zeros(len(times))
    intervals[1:] = np.where(idx[1:]==idx[:-1],np.diff(times),0.)
    repeated = confirm(x,lengths,intervals,current)
    return dict(current,**{'repeat_'+k:v for k,v in repeated.items()})


def thresholds(folder,weights):
    a,lengths,_ = gather(folder,'tune')
    idx = owners(lengths)
    out = {}
    for m,values in proposals(a,lengths,weights).items():
        top = np.full(len(lengths),-np.inf)
        np.maximum.at(top,idx,values)
        controls = np.sort(top[::3])
        for alpha in LEVELS:
            rank = int(np.ceil((len(controls)+1)*(1.-alpha)))
            if not np.isfinite(controls[rank-1]):
                raise ValueError('too few control responses')
            out[m,alpha] = float(controls[rank-1])
    return out


def results(folder,split):
    weights = train(folder)
    cuts = thresholds(folder,weights)
    a,lengths,truth = gather(folder,split)
    idx = first_pass(a[:,META.index('reference')],lengths,.5)
    records = {('reference',0.):evaluate(a,lengths,truth,idx,True)}
    for m,values in proposals(a,lengths,weights).items():
        for alpha in LEVELS:
            idx = first_pass(values,lengths,cuts[m,alpha])
            records[m,alpha] = evaluate(a,lengths,truth,idx)
    for row in summary(records,cuts,split,compare_parent=True):
        if row['method'].startswith('repeat_') and (row['size_m']=='all' or row['offset_s']=='all'):
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=('test','tune'),required=True)
    a = p.parse_args()
    save(a.out,results(a.folder,a.split))
