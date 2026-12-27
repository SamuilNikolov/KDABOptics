"""When does hidden state age mask or amplify a real along-track change?"""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from .age_results import ratio
from .joint_fault_results import read_scores,score
from .joint_fault_trials import SETS
from .receiver_results import save
from .revision_trials import clips


def alignment(row):
    """Pair the two imposed directions. The age label is for scoring only."""
    if row['age_step_m']==0.:
        raise ValueError('expected nonzero age effect')
    def raw(x):
        return {'raw':x['estimates']['raw']}
    ahead,behind = [v for _,v in score(row,1,raw,('raw',))]
    return (ahead,behind) if row['age_step_m']>0. else (behind,ahead)


def report(source):
    role,start,count = SETS['test']
    totals = defaultdict(lambda:defaultdict(lambda:np.zeros(12)))
    for r in source:
        if r['channel']!='both':
            continue
        same,opposite = alignment(r)
        block = (r['seed']-start)//12
        keys = ('response','eligible','initial','within5','paired')
        item = np.array([1,r['arms']['0'] is not None]+
                        [x[k] for x in (same,opposite) for k in keys],float)
        for case in (r['case'],'all'):
            totals[case,r['size'],r['offset']][block] += item
            totals[case,0.,'all'][block] += item
    for (case,size,offset),clusters in sorted(totals.items()):
        expected = len(clips(role))*(4 if case=='all' else 1)*(1 if size else 12)*2
        if set(clusters)!=set(range(count//12)) or any(v[0]!=expected for v in clusters.values()):
            raise ValueError('missing paired cells')
        matrix = np.array(list(clusters.values()))
        result = dict(case=case,size_m=size or 'all',offset_s=offset)
        labels = ['pairs','control_response']+[s+'_'+k for s in ('reinforcing','opposing')
                                               for k in keys]
        result.update({k:int(v) for k,v in zip(labels,matrix.sum(axis=0),strict=True)})
        for i,key in enumerate(keys):
            delta = matrix[:,i+2]-matrix[:,i+7]
            result[key+'_pp'],result[key+'_se_pp'] = ratio(delta,matrix[:,0])
        yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,report(read_scores(a.folder,'test')))
