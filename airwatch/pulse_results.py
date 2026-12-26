"""Calibrate receipt warnings on benign histories. Keep paired harms visible."""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

from .pulse_clock import NAMES,evidence,warnings
from .pulse_trials import CASES,SPLITS,read
from .receiver_results import save
from .revision_trials import clips

ORDINARY = ('normal','renewal','wander','missed')


def observed(event):
    if event is None:
        return None
    return evidence(**{key:event[key] for key in ('receipts','gap','value','speed','sd')})


def calibrate(rows):
    first,n = SPLITS['train']
    maxima = []
    for r in rows:
        if r['seed'] not in range(first,first+n) or r['name'] not in clips('train'):
            raise ValueError('use development recordings and seeds only')
        if r['case'] in ORDINARY:
            scores = [observed(event) for event in r['arms'].values()]
            active = [[s[key] for key in NAMES] for s in scores if s is not None]
            if active:
                maxima.append(np.max(active,axis=0))
    if len(maxima)<80:
        raise ValueError('insufficient development support')
    limits = np.quantile(maxima,.97,axis=0,method='higher')
    return dict(zip(NAMES,limits.tolist(),strict=True)),len(maxima)


def compare(arms,limits):
    scores = {k:observed(event) for k,event in arms.items()}
    flags = {k:warnings(s,limits) for k,s in scores.items()}
    for method in NAMES:
        control = arms['0'] is not None
        result = dict(controls=1,false=int(control),covered_false=int(scores['0'] is not None),
                      flagged_false=int(flags['0'][method]),shifted=2)
        for key,side in [('1','ahead'),('-1','behind')]:
            event = arms[key]
            good = bool(event and event['verified'] and not event['early']
                        and event['value']*int(key)>0.)
            accurate = good and abs(event['value']-int(key)*25.)<=5.
            flag = flags[key][method]
            result.update({side:int(good),'lost_'+side:int(good and flag)})
            for label,condition in (('responses',event is not None),('covered',scores[key] is not None),
                                    ('flagged',flag),('accurate',accurate),
                                    ('lost_accurate',accurate and flag),
                                    ('paired',accurate and not control),
                                    ('lost_paired',accurate and not control and flag)):
                result[label] = result.get(label,0)+int(condition)
        yield method,result


def summary(rows,limits,calibration):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    for row in rows:
        for method,counts in compare(row['arms'],limits):
            dest = groups[row['case'],method][row['seed']]
            for key,value in counts.items():
                dest[key] += value
    for case in CASES:
        for method in NAMES:
            group = groups[case,method]
            first,n = SPLITS['test']
            if set(group)!=set(range(first,first+n)) or any(
                    a['controls']!=len(clips('test')) for a in group.values()):
                raise ValueError('incomplete evaluation')
            result = dict(case=case,rule=method,threshold=round(limits[method],10),
                          calibration=calibration,seeds=n)
            for key in next(iter(group.values())):
                result[key] = sum(a[key] for a in group.values())
            for label,mult in [('flagged_false',1),('lost_accurate',2),('lost_paired',2)]:
                delta = np.array([100.*a[label]/(mult*a['controls']) for a in group.values()])
                result[label+'_pp'] = round(float(delta.mean()),4)
                result[label+'_se_pp'] = round(float(delta.std(ddof=1)/np.sqrt(n)),4)
            yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,summary(read(a.folder,'test'),*calibrate(read(a.folder,'train'))))
