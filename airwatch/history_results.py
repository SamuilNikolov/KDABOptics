"""Whole-episode failure counts and the sensitivity cost of a directional floor."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import cycle_trials as cycle
from . import rebound_model as original
from . import rebound_trials as rebound
from . import return_trials as continuous
from . import shape_trials as shape
from .age_results import ratio
from .history_floor import (CONTEXTS,LEVELS,MODEL,components,credit,dynamic,fixed,
                            freeze,lower,validate)
from .receiver_results import save
from .revision_trials import clips
from .split_scan_model import first_pass,owners

STUDIES = {'fixed':rebound,'continuous':continuous,'cycle':cycle,'shape':shape}
THRESHOLDS = (0.,10.,25.)


def layout(study):
    source = STUDIES[study]
    if study in ('fixed','shape'):
        _,start,n = source.SETS['test']
        def design(i,name):
            return source.design('test',i,name) if study=='shape' else source.design('test',i)
    else:
        start,n = source.FIRST,source.N
        design = source.design
    sizes = [design(i,name)[0] for i in range(start,start+n) for name in clips('test')]
    return tuple(source.CASES),np.repeat(sizes,len(source.CASES)),n//12


def load(root,study):
    if study=='fixed':
        return fixed(original.data(root/'Rebound','test'))
    if study=='shape':
        return dynamic(root/'Shape','test')
    if study=='cycle':
        return fixed(cycle.data(root/'Cycle'))
    if study=='continuous':
        return fixed(continuous.data(root/'Return'))
    raise ValueError('unknown study')


def outcomes(limit,ns,labels,size,threshold):
    """Quantify every overclaim, even those after a correct first statement."""
    if (ns.sum()!=len(limit) or len(ns)!=len(size)*3 or np.any(ns<0)
            or not np.isfinite(limit).all() or threshold<0.):
        raise ValueError('bad histories')
    idx = owners(ns)
    def any_arm(flags):
        result = np.zeros(len(ns),bool)
        np.logical_or.at(result,idx,flags)
        return result.reshape(-1,3)
    magnitude = abs(limit)
    claims = magnitude>threshold
    # Historical credit refers to a previous or current state in this
    # direction. No future spatial error can justify a statement now.
    now,past = (credit(limit,labels,h) for h in (False,True))
    excessive = claims & (magnitude>now+1.e-6)
    excess = any_arm(excessive)
    historic = any_arm(claims & (magnitude>past+1.e-6))
    wrong = any_arm(claims & (now<=threshold))
    sent = any_arm(claims)
    first = first_pass(magnitude,ns,threshold)
    lag = np.append(labels['lag'],np.inf)[first].reshape(-1,3)
    control = sent[:,0]
    eligible = size>threshold
    valid = sent[:,1:] & ~excess[:,1:] & ~control[:,None] & eligible[:,None]
    def n(x):
        return x.sum(axis=1)
    return dict(triplets=np.ones(len(size),int),arms=np.full(len(size),2),
                eligible=2*eligible.astype(int),control=control,claimed=n(sent[:,1:]),
                excessive=n(excess[:,1:]),unsupported=n(wrong[:,1:]),
                any_excess=excess.any(axis=1),any_historic=historic.any(axis=1),
                supported=n(valid),start_ahead=valid[:,0],start_behind=valid[:,1],
                by6=n(valid & (lag[:,1:]<=6.)))


def summarize(study,cases,blocks,records,alpha,threshold,*,baseline='age75',alternate=None):
    ncase = len(cases)
    for j,case in enumerate(('all',*cases)):
        if j and (alpha!=.02 or threshold!=10.):
            continue
        def reduce(k,v):
            groups = v.reshape(-1,ncase)
            group = (groups[:,j-1] if j else groups.max(axis=1)
                     if k in ('any_excess','any_historic') else groups.sum(axis=1))
            return group.reshape(blocks,-1).sum(axis=1)
        stats = {m:{k:reduce(k,v) for k,v in r.items()} for m,r in records.items()}
        for (cal,method),total in stats.items():
            row = dict(study=study,case=case,calibration=cal,method=method,
                       target=alpha,threshold_m=threshold,blocks=blocks)
            row.update({k:int(v.sum()) for k,v in total.items()})
            groups = total['triplets']//(1 if j else ncase)
            row['groups'] = int(groups.sum())
            for name,denom in (('any_excess',groups),('any_historic',groups),
                               ('supported',total['eligible']),('by6',total['eligible'])):
                row[name+'_pct'],row[name+'_se'] = ratio(total[name],denom)
                secondary = (alternate,(cal,alternate)) if alternate else ('fixed',('fixed',method))
                for label,other in ((baseline,(cal,baseline)),secondary):
                    row[name+'_'+label+'_pp'],row[name+'_'+label+'_se'] = ratio(
                        total[name]-stats[other][name],denom)
            yield row


def results(root,spec,studies=tuple(STUDIES)):
    validate(spec)
    for study in studies:
        x,ns,labels = load(root,study)
        cases,size,blocks = layout(study)
        components_by_method = components(x,spec['weights'])
        for i,alpha in enumerate(LEVELS):
            for threshold in THRESHOLDS:
                records = {}
                for context in CONTEXTS:
                    for method,parts in components_by_method.items():
                        limit = lower(parts,spec['cuts'][context][method][i])
                        records[context,method] = outcomes(limit,ns,labels,size,threshold)
                yield from summarize(study,cases,blocks,records,alpha,threshold)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    spec = freeze(a.root,a.freeze) if a.freeze else json.loads(MODEL.read_text())
    save(a.out,results(a.root,spec))
