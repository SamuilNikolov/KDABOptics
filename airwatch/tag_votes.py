"""Require repeated same-direction support without looking beyond the release."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import tag_precision_results as precision
from . import aid_floor as aid
from .age_results import ratio
from .aid_results import score
from .endpoint_fit import estimates,constrain
from .history_floor import lower
from .receiver_results import save
from .split_scan_model import owners,first_pass


def votes(limit,rows,ns):
    """Every output requires the current release. A reset starts a new chain."""
    if (limit.shape!=(len(rows),) or not np.isfinite(limit).all() or ns.sum()!=len(rows)
            or (ns<0).any() or not np.isfinite(rows[:,:3]).all()
            or np.any((rows[:,0]==0.)&(limit!=0.))):
        raise ValueError('invalid vote history')
    groups = owners(ns)
    linked = ((groups[1:]==groups[:-1]) & (rows[1:,1]==0.) & (rows[:-1,0]>0.)
              & (rows[1:,0]>0.))
    delta = np.diff(rows[:,2])
    linked &= (delta>=.25)&(delta<=2.25)
    def prior(v):
        result = np.zeros_like(v)
        result[1:] = np.where(linked,v[:-1],0.)
        return result
    sign = np.sign(limit)
    last = prior(limit)
    a = np.maximum(0.,sign*last)
    b = np.maximum(0.,sign*prior(last))
    def agree(value):
        return sign*np.minimum(abs(limit),value)
    return dict(single=limit,two=agree(a),two_of_three=agree(np.maximum(a,b)),
                three=agree(np.minimum(a,b)))


def measure(part,cut,rows,ns,labels,size):
    limits = votes(lower(part,cut),rows,ns)
    select = np.zeros(len(rows),bool)
    for d in limits.values():
        first = first_pass(abs(d),ns,10.)
        select[first[first<len(rows)]] = True
    points = estimates(rows,ns,select)['both']
    for name,d in limits.items():
        point = constrain({'point':points},d)['point']
        yield name,score(d,(point,*part[1:]),ns,labels,size,10.)


def summarize(case,method,results):
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    for name,stats in results.items():
        row = dict(case=case,method=method,vote=name)
        for k in ('eligible','triplets','claimed','supported','by6','within5',
                  'control','excessive','any_excess'):
            row[k] = int(stats[k].sum())
            denom = blocks(stats['triplets' if k in ('control','any_excess') else 'eligible'])
            change = blocks(stats[k])-blocks(results['single'][k])
            row[k+'_pp'],row[k+'_se'] = ratio(change,denom)
        yield row


def results(folder):
    spec = aid.validate(json.loads(aid.MODEL.read_text()))
    study = precision.study
    role,start,n = study.SETS['test']
    size = np.array([study.design('test',i,name)[0] for i in range(start,start+n)
                     for name in study.clips(role)])
    for case,labels,rows,ns,parts in precision.batches(folder,'test',spec):
        for key in precision.METHODS:
            cut = spec['cuts']['both'][key][0]
            measured = dict(measure(parts[key],cut,rows,ns,labels,size))
            yield from summarize(case,key,measured)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
