"""Paired 1 Hz comparisons across hidden latency, clearances and reversals."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import blind_direction as m
from . import blind_band_results as panels
from .age_results import ratio
from .aid_cycle_results import expired
from .aid_results import score
from .receiver_results import save


def selections(panel,size):
    yield from panels.masks(panel,size)
    if panel=='dynamic':
        for j,shape in enumerate(m.changing.SHAPES):
            yield shape,np.arange(len(size))%9//3==j


def materials(root,panel):
    if panel!='dynamic':
        return panels.data(root,panel)
    study = m.changing
    meta,rows,x,ns = study.data(root/'UntimedChange','test')
    role,start,n = study.SETS['test']
    size = np.repeat([study.design('test',i,name)[0] for i in range(start,start+n)
                      for name in study.clips(role)],len(study.CASES))
    return m.band.inputs(rows,x,ns),ns,m.band.base.targets(meta),size


def report(stats,ref,take):
    def blocks(v):
        return (v*take).reshape(10,-1).sum(1)
    def any_group(v):
        return (v&take).reshape(-1,9).any(1)
    record = {}
    for k in ('triplets','eligible','control','supported','by6','within5','excessive','claimed',
              'after_clear','wrong_reversal','start_ahead','start_behind'):
        record[k] = int(blocks(stats[k]).sum())
        if k in ('supported','by6','within5','control'):
            denom = blocks(stats['triplets' if k=='control' else 'eligible'])
            change = blocks(stats[k].astype(float)-ref[k])
            record[k+'_pp'],record[k+'_se'] = ratio(change,denom)
    groups = any_group(np.ones_like(take))
    excess = any_group(stats['any_excess'])
    record['groups'] = int(groups.sum())
    record['affected'] = int(excess.sum())
    difference = excess.astype(float)-any_group(ref['any_excess'])
    record['affected_pp'],record['affected_se'] = ratio(
        difference.reshape(10,-1).sum(1),groups.reshape(10,-1).sum(1))
    n = record['supported']
    record['mae_m'] = round(float(blocks(stats['sum_error']).sum()/n),4) if n else ''
    return record


def results(root,spec):
    model = m.validate(spec)
    weights = m.sources()
    for panel in (*panels.PANELS,'dynamic'):
        q,ns,labels,size = materials(root,panel)
        records = {}
        for mode,key,d,part in m.estimates(q,model,weights):
            stats = score(d,part,ns,labels,size,10.)
            stats.update(expired(d,ns,labels,10.))
            records[mode,key] = stats
        for (mode,key),stats in records.items():
            for subset,take in selections(panel,size):
                yield dict(panel=panel,subset=subset,method=key,calibration=mode,
                           **report(stats,records[mode,'fit_pair'],take))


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
