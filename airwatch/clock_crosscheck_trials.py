"""Counterfactual second-clock veto on the frozen paired 1 Hz histories."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .age_provenance import Tags,compare
from .age_provenance_trials import windows,summarize
from .clock_crosscheck import check

SCENES=('fresh','jitter','mixed','false_valid','silent_restart','restart')
CHANNELS=('sparse','half','full','coarse','shared_fault','second_fault')


def channels(actual,primary,seed=382):
    """Additional simulated age measurements, never derived from optical motion."""
    rng=np.random.default_rng(seed)
    roll=rng.random(actual.shape)
    err=rng.uniform(-1.,1.,actual.shape)
    offset=rng.uniform(-.30,.30,(len(actual),1))
    for mode in CHANNELS:
        p={'sparse':.2,'half':.5}.get(mode,1.)
        jitter=.20 if mode=='coarse' else .05
        h=actual+offset+jitter*err
        if mode=='shared_fault':
            # An apparent independent instrument repeats the primary's source error.
            h=primary.age+offset
        if mode=='second_fault':
            h[:,5:]+=.40
        valid=(roll<p)&np.isfinite(h)
        yield mode,Tags(np.where(valid,h,np.nan),valid.astype(int),
                        np.full(h.shape,jitter),np.full(h.shape,.30))


def evaluate(base):
    for info,age,tags,_,delta,speed,t,usable,wrong,delivered in windows(base):
        if info['case'] not in SCENES:
            continue
        primary=compare(delta,speed,t,usable,tags)
        suspect=(wrong&usable).any(axis=1)
        for channel,other in channels(age,tags):
            gate=check(t,delivered,tags,other)
            for require in (False,True):
                result=gate.apply(primary,require=require)
                yield dict(**info,channel=channel,require=int(require),
                           original=int(primary.eligible.sum()),
                           tested=int((primary.eligible&gate.tested).sum()),
                           vetoed=int((primary.eligible&gate.conflict).sum()),
                           **summarize(result,suspect))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',nargs='+',type=Path)
    args=p.parse_args()
    if len(set(b.name for b in args.trials))!=len(args.trials):
        p.error('duplicate trials')
    rows=[r for base in args.trials for r in evaluate(base)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
