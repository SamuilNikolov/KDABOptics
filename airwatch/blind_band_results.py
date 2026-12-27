"""Measure simultaneous interval failures, directional support and point accuracy."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import blind_band as m
from .age_results import ratio
from .aid_results import score
from .receiver_results import save
from .split_scan_model import owners,first_pass

PANELS = dict(previous=(m.base.study,'Untimed'),transfer=(m.transfer,'UntimedRange'))


def masks(panel,size):
    yield 'all',np.ones(len(size),bool)
    yield 'small',size<25.
    yield 'middle',(size>=25.)&(size<65.)
    yield 'large',size>=65.
    if panel=='transfer':
        for j,age in enumerate(m.transfer.DELAYS):
            yield age,np.arange(len(size))%9//3==j


def data(root,panel):
    study,folder = PANELS[panel]
    meta,rows,x,ns = study.data(root/folder,'test')
    role,start,n = study.SETS['test']
    size = np.repeat([study.design('test',i,name)[0] for i in range(start,start+n)
                      for name in study.clips(role)],len(study.CASES))
    return m.inputs(rows,x,ns),ns,m.base.targets(meta),size


def fixed(q,ns,labels,size):
    original = m.base.validate(json.loads(m.base.MODEL.read_text()))
    d,part = next((d,p) for key,d,p in m.base.limits(q['base'],original,0) if key=='fit_pair')
    record = score(d,part,ns,labels,size,10.)
    return d,record


def evaluate(q,ns,labels,size,reference,part,cut):
    """Keep all intervals, including those too wide for a directional claim."""
    active = q['active']
    lo,mid,hi,d = m.band(part,cut,active)
    low,high = m.targets(labels)
    misses = active&((lo>low+1.e-6)|(hi<high-1.e-6))
    idx = owners(ns)//3
    def by_triplet(v):
        return np.bincount(idx,v,minlength=len(size))
    stats = score(d,(mid,0.,1.,active),ns,labels,size,10.)
    stats['miss'] = by_triplet(misses)>0
    stats['width'] = by_triplet((hi-lo)*active)
    stats['narrow'] = by_triplet((hi-lo<=20.)&active)
    signed,original = reference
    used = first_pass(abs(signed),ns,10.)
    if np.any(~active[used[used<len(active)]]):
        raise ValueError('ineligible reference')
    # Preserve the original sign and lower estimate for matched point scoring.
    point = np.sign(signed)*np.maximum(abs(signed),np.sign(signed)*mid)
    at = score(signed,(point,0.,1.,active),ns,labels,size,10.)
    stats['fixed_n'] = original['supported']
    stats['fixed_within5'] = at['within5']
    stats['fixed_error'] = at['sum_error']
    stats['gain'] = at['within5']-original['within5']
    stats['saved'] = original['sum_error']-at['sum_error']
    return stats


def report(stats,take):
    def blocks(z):
        return (z*take).reshape(10,-1).sum(1)
    def any_group(z):
        return int((z&take).reshape(-1,9).any(1).sum())
    def per(n,d):
        count = blocks(stats[d]).sum()
        return round(float(blocks(stats[n]).sum()/count),4) if count else ''
    names = ('eligible','claimed','supported','control','by6','within5','excessive',
             'seen','opportunities','narrow','fixed_n','fixed_within5')
    out = {k:int(blocks(stats[k]).sum()) for k in names}
    out.update(groups=any_group(np.ones_like(take)),groups_seen=any_group(stats['seen']>0),
               any_miss=any_group(stats['miss']),any_excess=any_group(stats['any_excess']),
               mean_width_m=per('width','opportunities'),mae_m=per('sum_error','supported'),
               fixed_mae_m=per('fixed_error','fixed_n'))
    out['fixed_gain_pp'],out['fixed_gain_se'] = ratio(blocks(stats['gain']),blocks(stats['eligible']))
    out['fixed_saved_m'],out['fixed_saved_se'] = ratio(blocks(stats['saved']),100.*blocks(stats['fixed_n']))
    return out


def results(root,model):
    spec = m.validate(model)
    for panel in PANELS:
        q,ns,labels,size = data(root,panel)
        ref = fixed(q,ns,labels,size)
        for name,part in m.candidates(q,spec['weights']):
            for mode in m.MODES:
                cut = spec['cuts'][mode][name]
                stats = evaluate(q,ns,labels,size,ref,part,cut)
                for band,take in masks(panel,size):
                    yield dict(panel=panel,subset=band,method=name,calibration=mode,
                               cut=cut,**report(stats,take))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=m.MODEL)
    p.add_argument('--train',action='store_true')
    a = p.parse_args()
    if a.train:
        m.freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text())))
