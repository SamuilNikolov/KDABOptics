"""Score variable speed errors and hidden position age in paired timing blocks."""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from .forward_run import BLOCK,CASES,FIELDS,METHODS,read,schedule
from .receiver_results import save


def estimates(values):
    """Input columns are restricted to observable evidence."""
    result = {name:values[name] for name in METHODS}
    weight = np.clip((np.abs(values['joint'])-.5)/1.25,0.,1.)
    weight *= np.where(values['consensus']>.5,1.,.35)
    result['blend'] = values['raw']+weight*(values['combined']-values['raw'])
    return result


# The version-one writer uses 'optical' for both a speed and a distance.
# Preserve the source manifest and give the first column explicit units here.
COLUMNS = list(FIELDS)
COLUMNS[COLUMNS.index('optical')] = 'optical_mps'
if len(set(COLUMNS))!=len(FIELDS):
    raise ValueError('ambiguous record layout')

OBSERVABLE = ('speed','z','scatter','sigma','n','time','velocity','optical_mps','information',
              'joint','consensus',*METHODS)


def score(batch,size,horizon,estimator=estimates):
    """Each row is one camera clip, profile and arm inside the same timing seed."""
    x = {name:batch[...,horizon,j].astype(float) for j,name in enumerate(COLUMNS)}
    models = estimator({k:x[k] for k in OBSERVABLE})
    truth = np.array([0.,size,-size])
    active = x['active']>0.
    bad = active & ((x['link']==0.) | (x['early']>0.))
    quiet = ~active[:,:,:1]
    eligible = active & quiet & ~bad & (truth*batch[...,0,COLUMNS.index('raw')]>0.)
    def success(value):
        return eligible & (truth*value>0.) & (np.abs(value-truth)<=5.)
    baseline = success(x['raw'])
    for name,value in models.items():
        hit = success(value)
        def count(a):
            return a.sum(axis=(0,2))
        yield name,dict(
            false=active[:,:,0].sum(axis=0),eligible=count(eligible),
            accurate=count(hit),ahead=hit[:,:,1].sum(axis=0),behind=hit[:,:,2].sum(axis=0),
            sign_loss=count(eligible & (value*truth<=0.)),
            gained=count(hit & ~baseline),lost=count(baseline & ~hit),
            error=np.where(eligible,np.abs(value-truth),0.).sum(axis=(0,2)),
            signed_error=np.where(eligible,value-truth,0.).sum(axis=(0,2)))


def summarize(records,limit,estimator=estimates):
    if limit<2*BLOCK or limit%BLOCK:
        raise ValueError('use two or more complete blocks')
    groups = defaultdict(dict)
    seen = 0
    for i,batch in records:
        if i!=seen or i>=limit:
            raise ValueError('unexpected seed sequence')
        size = schedule(i)[1]
        for j,h in enumerate((0.,3.5)):
            for method,counts in score(batch,size,j,estimator):
                for split in (size,'all'):
                    out = groups[h,method,split]
                    for key,values in counts.items():
                        out[key] = out.get(key,0)+values
                    out['controls'] = out.get('controls',0)+len(batch)
                    difference = (counts['gained']-counts['lost'])*50./len(batch)
                    if 'blocks' not in out:
                        out['blocks'] = np.zeros((limit//BLOCK,len(CASES)))
                    out['blocks'][i//BLOCK] += difference/(BLOCK if split=='all' else 3)
        seen += 1
    if seen!=limit:
        raise ValueError('incomplete run')
    for case_id,case in enumerate(CASES):
        for (h,method,size),out in groups.items():
            ctr = out['controls']
            n = 2*ctr
            blocks = out['blocks'][:,case_id]
            row = dict(case=case,size=size,model=method,horizon_s=h,blocks=len(blocks),n=n,controls=ctr)
            for key in ('false','eligible','accurate','ahead','behind','sign_loss','gained','lost'):
                row[key] = int(out[key][case_id])
            row['pp'] = round(float(blocks.mean()),5)
            row['se_pp'] = round(float(blocks.std(ddof=1)/np.sqrt(len(blocks))),5)
            for k in ('error','signed_error'):
                row['mean_'+k+'_m'] = (round(float(out[k][case_id])/row['eligible'],4)
                                        if row['eligible'] else '')
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--limit',type=int,required=True)
    a = p.parse_args()
    save(a.out,summarize(read(a.folder,a.limit),a.limit))
