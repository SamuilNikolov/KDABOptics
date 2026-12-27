"""Stratify observed lower limits after inference by injected size and onset."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .anchor_floor import targets
from .history_floor import LEVELS,credit
from .history_results import outcomes
from .receiver_results import save
from .split_scan_model import owners
from .yaw_age_floor import MODEL,limits,prepare,study,validate


def bands(size,offset):
    if size.shape!=offset.shape or not np.isfinite([size,offset]).all():
        raise ValueError('mismatched scenarios')
    return dict(all=np.ones(len(size),bool),small=size<25.,medium=(size>=25.)&(size<45.),
                large=size>=45.,earlier=offset<-1.,near=abs(offset)<=1.,later=offset>1.)


def severity(d,ns,labels):
    """Largest amount above truth in each history, with silent ones at zero."""
    hi = np.zeros(len(ns))
    error = np.where(abs(d)>10.,abs(d)-credit(d,labels),0.)
    np.maximum.at(hi,owners(ns),error)
    return hi.reshape(-1,3)


def rows(folder):
    spec = json.loads(MODEL.read_text())
    old = validate(spec)
    meta,linked,x,ns = study.data(folder,'test')
    packed = prepare(linked,x,ns,old)
    del x
    estimates = limits(packed,old,spec,LEVELS.index(.02))
    role,start,n = study.SETS['test']
    scenarios = [study.design('test',i,name)[:2] for i in range(start,start+n)
                 for name in study.clips(role)]
    size,offset = np.repeat(np.array(scenarios),len(study.CASES),axis=0).T
    labels = targets(meta)
    which = np.tile(study.CASES,len(scenarios))
    mask = bands(size,offset)
    def block(v):
        return v.reshape(n//12,-1).sum(1)
    ref = outcomes(estimates['recal'],ns,labels,size,10.)
    for method,d in estimates.items():
        score = outcomes(d,ns,labels,size,10.)
        peak = severity(d,ns,labels)
        for case in ('all',*study.CASES):
            for name,keep in mask.items():
                if case!='all':
                    keep = keep&(which==case)
                row = dict(method=method,case=case,band=name)
                row.update({k:int(v[keep].sum()) for k,v in score.items()})
                for k in ('supported','start_ahead','start_behind','by6','control'):
                    denom = block(keep*(score['eligible'] if k in ('supported','by6')
                                        else score['triplets']))
                    row[k+'_pct'],row[k+'_se'] = ratio(block(keep*score[k]),denom)
                    row[k+'_recal_pp'],row[k+'_recal_se'] = ratio(
                        block(keep*(score[k].astype(int)-ref[k])),denom)
                # Condition on excessive histories only for the severity summary.
                for label,z in (('control',peak[keep,0]),('shift',peak[keep,1:])):
                    positive = z[z>1.e-6]
                    row[label+'_errors'] = len(positive)
                    for p in (50,90,100):
                        row[label+f'_over_m_p{p}'] = (round(float(np.percentile(positive,p)),4)
                                                      if len(positive) else '')
                yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,rows(a.folder))
