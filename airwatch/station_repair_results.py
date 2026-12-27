"""Score one-time projection from gaps across independent receipt streams."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .receiver_results import save
from .state_stamp_results import score
from . import station_repair_trials as original


def read(folder,study=original):
    if json.loads((folder/'design.json').read_text())!=study.plan():
        raise ValueError('different trial')
    return np.stack([study.decode(folder/f'{i}.gz',i)
                     for i in range(study.FIRST,study.FIRST+study.N)])


def summary(batch,study=original,refs=('raw','repair12','supported12'),extra=()):
    n,first = study.N,study.FIRST
    methods = (*study.METHODS,*extra)
    shape = (n,len(study.clips('test')),len(study.CASES),len(methods),3,len(study.FIELDS))
    if batch.shape!=shape or not np.isfinite(batch).all() or n%12:
        raise ValueError('expected complete paired trial')
    magnitudes = np.array([study.design(i)[0] for i in range(first,first+n)])
    truth = magnitudes[:,None,None,None,None]*np.array([1.,-1.])
    for field,h in (('first',0.),('revised',3.5)):
        records = score(batch,truth,field)
        for size in ('all',*study.SIZES):
            mask = magnitudes>0 if size=='all' else magnitudes==size
            for c,case in enumerate(study.CASES):
                counts = {m:{k:v[mask,:,c,i].reshape(n//12,-1).sum(axis=1)
                             for k,v in records.items()} for i,m in enumerate(methods)}
                for m,values in counts.items():
                    out = dict(case=case,method=m,size_m=size,horizon_s=h,blocks=n//12)
                    out.update({k:int(v.sum()) for k,v in values.items()
                                if k not in ('delta','error','common')})
                    out['mae_m'] = (round(float(values['error'].sum())/out['eligible'],5)
                                    if out['eligible'] else '')
                    for name in ('false','paired','first_by6'):
                        den = values['controls' if name=='false' else 'n']
                        out[name+'_pct'],out[name+'_se'] = ratio(values[name],den)
                        for ref in refs:
                            out[name+'_'+ref+'_pp'],out[name+'_'+ref+'_se'] = ratio(
                                values[name]-counts[ref][name],den)
                    yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,summary(read(a.folder)))
