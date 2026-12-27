"""Can the measured residual clear a calibrated age-only response threshold?"""
import argparse
from collections import defaultdict
import math
from pathlib import Path

import numpy as np

from .age_results import ratio
from .joint_fault_results import evaluate
from .joint_fault_trials import SETS
from .receiver_results import save
from .revision_trials import clips

SCORES = ('metre','seconds','margin','robust')
LEVELS = (.05,.01)
FIXED = ('any','budget600','budget750')


def evidence(x):
    d,s,v,h = x['estimates']['raw'],x['sigma'],x['speed'],x['learned']['huber']
    if not all(math.isfinite(z) for z in (d,s,v,h)) or min(v,s)<=0.:
        raise ValueError('invalid speed or uncertainty')
    return dict(metre=abs(d),seconds=abs(d)/v,margin=(abs(d)-.75*v)/s,
                robust=(abs(h)-.75*v)/s if d*h>0. else -math.inf)


def cutoffs(source):
    """One maximum over zero-shift variants per development clip and seed."""
    role,start,n = SETS['tune']
    worst = defaultdict(lambda:defaultdict(lambda:-math.inf))
    seen = defaultdict(int)
    for row in source:
        key = row['seed'],row['name']
        if not start<=key[0]<start+n or key[1] not in clips(role):
            raise ValueError('only tune rows may calibrate')
        seen[key] += 1
        control = row['arms']['0']
        if control:
            for j,x in enumerate(control['results']):
                for method,value in evidence(x).items():
                    worst[j,method][key] = max(worst[j,method][key],value)
    if len(seen)!=len(clips(role))*n or set(seen.values())!={14}:
        raise ValueError('missing development variants')
    result = {}
    for j in range(2):
        for method in SCORES:
            v = sorted(worst[j,method][k] for k in seen)
            for alpha in LEVELS:
                rank = math.ceil((len(v)+1)*(1.-alpha))
                result[j,method,alpha] = v[rank-1] if rank<=len(v) else math.inf
    return result


def gates(x,j,cal):
    d,v,s = abs(x['estimates']['raw']),x['speed'],x['sigma']
    values = evidence(x)
    return {'any':True,'budget600':d>.60*v+2.*s,'budget750':d>.75*v+2.*s,
            **{f'{m}_{round(100*a)}':values[m]>cal[j,m,a] for m in SCORES for a in LEVELS}}


def summarize(source,cal):
    role,start,n = SETS['test']
    methods = (*FIXED,*(f'{m}_{round(a*100)}' for m in SCORES for a in LEVELS))
    groups = defaultdict(lambda:np.zeros((n//12,len(methods),9),int))
    seen = set()
    for r in source:
        i = r['seed']-start
        key = r['seed'],r['name'],r['case'],r['channel'],r['direction']
        if key in seen or not 0<=i<n or r['name'] not in clips(role):
            raise ValueError('invalid held trial')
        seen.add(key)
        for j in range(2):
            def flags(e):
                if not e:
                    return np.zeros(len(methods),bool)
                accept = gates(e['results'][j],j,cal)
                return np.array([accept[m] for m in methods])
            false = flags(r['arms']['0'])
            totals = np.zeros((len(methods),9),int)
            totals[:,0] = 1
            totals[:,1] = false
            for sign in (1,-1):
                event = r['arms'][str(sign)]
                if not event:
                    continue
                passed = flags(event)
                totals[:,2] += passed
                if not event['verified'] or event['early']:
                    totals[:,3] += passed
                    continue
                d = event['results'][j]['estimates']['raw']
                if d*sign<=0. or event['results'][0]['estimates']['raw']*sign<=0.:
                    totals[:,4] += passed
                    continue
                right = passed & ~false
                totals[:,5] += passed
                totals[:,6] += right
                totals[:,7] += right & (abs(d-sign*r['size'])<=5.)
                totals[:,8] += right & (event['delay']<=6.)
            for case,size in (('all','all'),('all',r['size']),(r['case'],'all')):
                groups[j,case,str(size)][i//12] += totals
    if len(seen)!=n*len(clips(role))*28:
        raise ValueError('incomplete test split')
    labels = ('controls','false','response','unverified_or_early','wrong','signed','paired',
              'within5','first_by6')
    for (j,case,size),a in sorted(groups.items()):
        for m,method in enumerate(methods):
            x = a[:,m,:]
            threshold = ''
            if method not in FIXED:
                name,alpha = method.split('_')
                threshold = round(cal[j,name,int(alpha)/100.],7)
            result = dict(case=case,size_m=size,horizon_s=3.5*j,method=method,cutoff=threshold)
            result.update({k:int(v) for k,v in zip(labels,x.sum(axis=0),strict=True)})
            result['n'] = 2*result['controls']
            for label,pos,den in (('false',1,1),('paired',6,2),('within5',7,2)):
                result[label+'_pct'],result[label+'_se'] = ratio(x[:,pos],x[:,0]*den)
                result[label+'_delta_pp'],result[label+'_paired_se'] = ratio(
                    x[:,pos]-a[:,2,pos],x[:,0]*den)
            yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    cal = cutoffs(evaluate(a.folder,'tune',True))
    save(a.out,summarize(evaluate(a.folder,'test',True),cal))
