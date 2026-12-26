"""Compare speed-error treatments on identical first responses and revisions."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from .receiver_results import save
from .track_revision import HORIZONS
from .transfer_eval import paired
from .velocity_fit import fit,METHODS
from .velocity_tapes import read,SPLITS


def evaluate(r,j):
    stats = {m:dict(errors=[],wrong=0,accurate=0,eligible=0,updated=0,ahead=0,behind=0)
             for m in METHODS}
    for sign in ('1','-1'):
        event = r['arms'][sign]
        if not event or event['early'] or not event['verified'] or r['arms']['0']:
            continue
        d = int(sign)*r['size']
        first = event['first']
        if first['estimate']*d<=0.:
            continue
        update = event['updates'][j]
        values,_ = fit(first,update,event['audit'])
        for name,value in values.items():
            s = stats[name]
            s['eligible'] += 1
            s['updated'] += int(update['n']>first['before']+first['after'])
            s['wrong'] += int(d*value<=0.)
            s['errors'].append(abs(value-d))
            if abs(value-d)<=5. and d*value>0:
                s['accurate'] += 1
                s['ahead' if d>0. else 'behind'] += 1
    return stats


def aggregate(data):
    groups = defaultdict(list)
    for r in data:
        size = r['size'] if r['role']=='fixed' else 'continuous'
        stats = [evaluate(r,j) for j in range(len(HORIZONS))]
        groups[r['case'],size].append((r['seed'],bool(r['arms']['0']),stats))
    for (case,size),rows in sorted(groups.items()):
        seeds,alarms,stats = zip(*rows)
        def accuracy(j,m):
            return np.asarray([s[j][m]['accurate'] for s in stats])/2.
        for j,h in enumerate(HORIZONS):
            for method in METHODS:
                selected = [s[j][method] for s in stats]
                out = dict(case=case,size=size,model=method,horizon_s=h,n=2*len(rows),
                           controls=len(rows),false=sum(alarms))
                for k in ('eligible','updated','wrong','accurate','ahead','behind'):
                    out[k] = sum(s[k] for s in selected)
                for a,label in [(j,'same'),(0,'initial')]:
                    out[label+'_pp'],out[label+'_se'] = paired(accuracy(j,method),accuracy(a,'raw'),seeds)
                errors = [e for s in selected for e in s['errors']]
                out['median_m'] = round(median(errors),4) if errors else ''
                out['p90_m'] = round(float(np.percentile(errors,90)),4) if errors else ''
                yield out


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--role',choices=SPLITS,required=True)
    a = parser.parse_args()
    save(a.folder/(a.role+'.csv'),aggregate(read(a.folder,a.role)))
