"""Paired tests of position-time precision before the first optical response."""
import argparse
import json
from pathlib import Path

import numpy as np

from .age_results import ratio
from .receiver_results import save
from .state_stamp_trials import SETS,SIZES,CASES,FIELDS,METHODS,SHAPE,design,decode,plan
from .revision_trials import clips


def read(folder,split):
    role,start,n = SETS[split]
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different trial version')
    return np.stack([decode(folder/f'{i}.gz',i,role) for i in range(start,start+n)])


def score(batch,truth,field):
    """Dimensions are seed, clip, case, method, then control/ahead/behind."""
    def get(key):
        return batch[...,FIELDS.index(key)]
    response = get('response')>0.
    control = response[...,0]
    active = response[...,1:]
    eligible = active & (get('verified')[...,1:]>0.) & (get('early')[...,1:]==0.)
    correct = eligible & (truth*get('first')[...,1:]>0.)
    distance = get(field)[...,1:]
    error = np.abs(distance-truth)
    hit = correct & (truth*distance>0.) & (error<=5.)
    strict = hit & ~control[...,None]
    base = strict[:,:,:,:1,:]
    changed = np.where(eligible,error,0.)
    good = eligible & eligible[:,:,:,:1,:]
    delta = np.where(good,changed-changed[:,:,:,:1,:],0.)
    def both(mask):
        return mask.sum(axis=-1)
    return dict(controls=np.ones_like(control,float),false=control,
                false_added=control & ~control[...,:1],false_saved=~control & control[...,:1],
                n=np.full_like(control,2.,float),response=both(active),eligible=both(eligible),
                early=both(active & (get('early')[...,1:]>0.)),initial=both(correct),
                within5=both(hit),paired=both(strict),ahead=strict[...,0],behind=strict[...,1],
                gained=both(strict & ~base),lost=both(base & ~strict),
                first_by6=both(strict & (get('delay')[...,1:]<=6.)),
                error=both(changed),common=both(good),delta=both(delta))


def summary(batch,split):
    role,start,n = SETS[split]
    if (batch.shape!=(n,len(clips(role)),*SHAPE) or not np.isfinite(batch).all()
            or n%12 or n<24 or METHODS[0]!='raw'):
        raise ValueError('require a complete paired study')
    magnitudes = np.array([design(split,i)[0] for i in range(start,start+n)])
    truth = magnitudes[:,None,None,None,None]*np.array([1.,-1.])
    for field,h in (('first',0.),('revised',3.5)):
        counts = score(batch,truth,field)
        for size in ('all',*SIZES):
            mask = magnitudes>0 if size=='all' else magnitudes==size
            for c,case in enumerate(CASES):
                for m,method in enumerate(METHODS):
                    out = dict(case=case,method=method,horizon_s=h,size_m=size,blocks=n//12)
                    totals = {k:x[mask,:,c,m].reshape(n//12,-1).sum(axis=1) for k,x in counts.items()}
                    out.update({k:int(v.sum()) for k,v in totals.items() if k not in ('delta','error')})
                    out['mae_m'] = (round(float(totals['error'].sum())/out['eligible'],5)
                                    if out['eligible'] else '')
                    for key,num,den in (('change',totals['gained']-totals['lost'],'n'),
                                        ('false',totals['false_added']-totals['false_saved'],'controls')):
                        out[key+'_pp'],out[key+'_se_pp'] = ratio(num,totals[den])
                    d,se = ratio(totals['delta'],totals['common'])
                    out['common_delta_m'],out['common_se_m'] = (
                        round(x/100.,6) if x!='' else '' for x in (d,se))
                    yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=SETS,required=True)
    a = p.parse_args()
    save(a.out,summary(read(a.folder,a.split),a.split))
