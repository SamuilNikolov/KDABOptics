"""Compare the first candidate, abstention and camera linkage under cancellation."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import age_cancel_trials as cancellation
from . import blind_direction as direction
from . import first_calibration as cal
from .age_results import ratio
from .aid_range_links import link_counts
from .receiver_results import save
from .split_scan_model import first_pass

SCREENS = dict(pair=('original','fit_pair'),extended=('extended','fit_pair'),
               ray=('extended','ray_guard'),guard=('combined','network_guard'),
               tail=('extended','tail'))
INTERVALS = ('frozen','first','first_worst','first_optical','worst')


def releases(q,ns,spec):
    """Return only the first crossing per history. Never search again after abstaining."""
    cuts = direction.validate(json.loads(direction.MODEL.read_text()))
    w = direction.sources()
    candidates = {k:(part,point) for k,part,point in direction.proposals(q,w)}
    for trigger,(mode,key) in SCREENS.items():
        part,point = candidates[key]
        d = direction.lower(part,cuts['cuts'][mode][key])
        i = first_pass(abs(d),ns,10.)
        which = np.flatnonzero(i<len(d))
        j = i[which]
        values = np.sign(d[j])*np.maximum(abs(d[j]),np.sign(d[j])*point[j])
        yield trigger,which,j,d[j],values
        if trigger!='pair':
            continue
        obs = cal.observations(q,j,d,w[1]['net'])
        for name in INTERVALS:
            lo,mid,hi = cal.intervals(obs,name,spec)
            bound = np.maximum(0.,lo)+np.minimum(0.,hi)
            keep = (abs(bound)>10.)&(bound*d[j]>0.)
            yield name,which[keep],j[keep],bound[keep],mid[keep]


def score(ns,labels,which,j,bound,point):
    """Labels enter only after final selection, including suppressed control candidates."""
    if len(ns)%3 or len(which)!=len(np.unique(which)) or (abs(bound)<=10.).any():
        raise ValueError('expected one qualifying report per selected history')
    def fill(flag):
        result = np.zeros(len(ns),bool)
        result[which] = flag
        return result.reshape(-1,3)
    y = labels['current'][j]
    issued = fill(True)
    control = issued[:,:1]
    same = (bound*y>0.)&labels['verified'][j]
    correct = fill(same)[:,1:]&~control
    valid = same&(abs(bound)<=abs(y)+1.e-6)
    good = fill(valid)[:,1:]&~control
    return dict(control=np.repeat(control,2,axis=1),issued=issued[:,1:],
                early=fill(y==0.)[:,1:],opposite=fill(bound*y<0.)[:,1:],
                excessive=fill(~valid)[:,1:],correct=correct,supported=good,
                by6=good&fill(labels['lag'][j]<=6.)[:,1:],
                within5=good&fill(abs(point-y)<=5.)[:,1:])


def compare(panel,records):
    def blocks(v):
        return v.reshape(10,-1).sum(1)
    cases = cancellation.CASES if panel=='cancel' else cal.small.CASES
    for key,stats in records.items():
        for i,case in enumerate(cases):
            ref = (i%3 if panel=='cancel' else 1)
            for col,sign in enumerate(('ahead','behind')):
                name = str(case) if panel=='small' else 'age_'+str(case[0])
                offset = case[1] if panel=='cancel' else ''
                row = dict(panel=panel,case=name,offset_s=offset,method=key,sign=sign)
                for k,v in stats.items():
                    per = v[i::9,col]
                    denom = blocks(np.ones_like(per))
                    row['histories'] = len(per)
                    row[k] = int(per.sum())
                    if k in ('supported','correct','control','within5','usable'):
                        for label,baseline in (('reference',v[ref::9,col]),('pair',records['pair'][k][i::9,col])):
                            diff = blocks(per)-blocks(baseline)
                            row[k+'_'+label+'_pp'],row[k+'_'+label+'_se'] = ratio(diff,denom)
                yield row


def results(root):
    spec = cal.validate(json.loads(cal.MODEL.read_text()))
    for panel,study,folder in (('small',cal.small,'SmallHidden'),
                               ('cancel',cancellation,'AgeCancel')):
        meta,rows,x,ns = study.data(root/folder,'test')
        q = cal.old.band.inputs(rows,x,ns)
        labels = cal.old.band.base.targets(meta)
        links = link_counts(meta,rows,ns)
        records = {}
        for key,*decision in releases(q,ns,spec):
            stats = score(ns,labels,*decision)
            if panel=='cancel':
                controls = stats['control'][:,0].reshape(-1,3,3)
                if np.any(controls!=controls[:,:,:1]):
                    raise ValueError('control depends on simulated displacement timing')
            records[key] = dict(stats,**links)
        yield from compare(panel,records)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.root))
