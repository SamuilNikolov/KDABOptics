"""First-answer comparison for original bearings, abrupt and smooth interventions."""
import argparse
from collections import defaultdict
from itertools import chain
from pathlib import Path
from statistics import median

import numpy as np

from .ray_path import METHODS
from .ray_path_model import Models
from .ray_path_trials import read
from .receiver_results import save
from .transfer_eval import paired

COUNTS = ('false','raw','wrong','signed','within5','ahead','behind','step','ramp','either','selective5')
PAIRED = ('false','within5','either','selective5')


def first(rows,models):
    hits = {}
    for row in rows:
        choices = list(row['accepted'])
        if row['x'] is not None:
            choices.extend(models.accept(row['x']))
        for method in choices:
            hits.setdefault(method,row)
    return hits


def counts(record,models):
    decisions = {sign:{move:first(seq,models) for move,seq in arms.items()}
                 for sign,arms in record['arms'].items()}
    for method in METHODS:
        out = dict.fromkeys(COUNTS,0)
        out.update(false=int(method in decisions['0']['original']),errors=[],delays=[])
        for sign in ('1','-1'):
            views = decisions[sign]
            hit = views['original'].get(method)
            moved = method in views['step'] or method in views['ramp']
            out['step'] += int(method in views['step'])
            out['ramp'] += int(method in views['ramp'])
            out['either'] += int(moved)
            if hit is None:
                continue
            out['raw'] += 1
            out['wrong'] += int(not hit['verified'])
            estimate = hit['estimate']
            if out['false'] or hit['early'] or not hit['verified'] or estimate*int(sign)<=0.:
                continue
            out['signed'] += 1
            err = abs(estimate-int(sign)*record['size'])
            out['errors'].append(err)
            out['delays'].append(hit['delay'])
            if err<=5.:
                out['within5'] += 1
                out['ahead' if sign=='1' else 'behind'] += 1
                out['selective5'] += int(not moved)
        yield method,out


def aggregate(records,models):
    groups = defaultdict(dict)
    for r in records:
        if r['role'] not in ('test','repeat','calibrate','stress'):
            raise ValueError('no training scores')
        result = dict(counts(r,models))
        for role in ([r['role'],'all'] if r['role'] in ('test','repeat') else [r['role']]):
            types = ['all']
            if role in ('all','stress'):
                types.append(r['name'].rsplit('_',1)[-1])
            for aircraft in types:
                g = groups[role,r['case'],r['size'],aircraft]
                key = r['seed'],r['name']
                if key in g:
                    raise ValueError('duplicate history')
                g[key] = result
    for (role,case,size,aircraft),g in sorted(groups.items()):
        order = sorted(g)
        seeds = [x[0] for x in order]
        for method in METHODS:
            n = len(order)
            row = dict(split=role,case=case,size=size,aircraft=aircraft,method=method,
                       controls=n,n=2*n)
            for k in COUNTS:
                row[k] = sum(g[q][method][k] for q in order)
            for k in PAIRED:
                def values(m):
                    return np.array([g[q][m][k] for q in order])/(1 if k=='false' else 2)
                row[k+'_pp'],row[k+'_se'] = paired(values(method),values('level'),seeds)
            for key,col in [('errors','median_error_m'),('delays','median_delay_s')]:
                items = [v for q in order for v in g[q][method][key]]
                row[col] = round(median(items),4) if items else ''
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--calibrate',action='store_true')
    a = p.parse_args()
    roles = ['calibrate'] if a.calibrate else ['test','repeat']
    save(a.out,aggregate(chain.from_iterable(read(a.folder,r) for r in roles),Models.load(a.model)))
