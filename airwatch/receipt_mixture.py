"""Scenario-weighted strict hits and control rates for hypothetical timing mixes."""
import argparse
from pathlib import Path

import numpy as np

from .age_results import ratio
from .receipt_switch_policy import pick
from .receipt_switch_results import assess,calibrate,load
from .receiver_results import save
from .receipt_switch_trials import SETS

FRACTIONS = (0.,.01,.05,.10,.25,.50,.75,1.)
METHODS = ('reference','both','blend','joint_both','joint_blend','learned_both')


def combine(ordinary,stress,p):
    if not 0.<=p<=1. or set(ordinary)!=set(stress):
        raise ValueError('invalid scenario weights')
    for k in ('controls','n'):
        if not np.array_equal(ordinary[k],stress[k]):
            raise ValueError('unequal denominators')
    return {k:(1.-p)*ordinary[k]+p*stress[k] for k in ordinary}


def results(folder):
    spec = calibrate(folder)
    x,lengths,case,_,truth = load(folder,'test')
    predictions = pick(x[:,6:],x[:,3:6],spec)
    blocks = SETS['test'][2]//12
    bank = {}
    for method in METHODS:
        raw = assess(x,lengths,predictions[method],truth)
        for label in ('normal','queue','state_age','alias','wander_queue'):
            idx = case[::3]==label
            bank[method,label] = {k:v[idx].reshape(blocks,-1).sum(axis=1) for k,v in raw.items()}
    for label in ('queue','state_age','alias','wander_queue'):
        for p in FRACTIONS:
            hybrid = {m:combine(bank[m,'normal'],bank[m,label],p) for m in METHODS}
            for m,totals in hybrid.items():
                out = dict(secondary=label,fraction=p,method=m,blocks=blocks)
                for key in ('false','within5','by6'):
                    den = totals['controls' if key=='false' else 'n']
                    out[key+'_pct'],out[key+'_se'] = ratio(totals[key],den)
                    out[key+'_pp'],out[key+'_paired_se'] = ratio(
                        totals[key]-hybrid['reference'][key],den)
                yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
