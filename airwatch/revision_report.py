"""Empirical first-hit and revision accuracy with every silent history retained."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from .receiver_results import save
from .revision_model import POINTS,BANDS,HORIZONS,load,interval,response_truth
from .revision_trials import read
from .transfer_eval import paired

COUNTS = ('false','shifted_hits','early','unverified','signed','within5','ahead','behind','updated')
INTERVALS = ('covered','directional','false_direction','correct_direction','accurate_direction')


def assess(r,method,index,spec):
    counts = dict.fromkeys(COUNTS,0)
    counts['false'] = int(r['arms']['0'] is not None)
    bands = {k:dict.fromkeys(INTERVALS,0) for k in BANDS}
    for cell in bands.values():
        cell['widths'] = []
        cell['all_covered'] = None
    errors,bias,available = [],[],[]
    for sign,event in r['arms'].items():
        if event is None:
            continue
        d = int(sign)
        truth = response_truth(r,sign,event)
        first = event['first']
        update = event['updates'][index]
        counts['updated'] += int(update['n']>first['before']+first['after'])
        counts['unverified'] += int(not event['verified'])
        counts['shifted_hits'] += int(d!=0)
        counts['early'] += int(d!=0 and event['early'])
        choices = {b:interval(first,update,method,b,spec) for b in BANDS}
        estimate = choices['nominal']['centre_m']
        correct = bool(truth*first['estimate']>0. and event['verified'] and not counts['false']
                       and truth*estimate>0.)
        accurate = correct and abs(estimate-truth)<=5.
        if correct:
            counts['signed'] += 1
            errors.append(abs(estimate-truth))
            bias.append(d*(estimate-truth))
            available.append(event['delay']+update['available_s']-first['decision'])
        if accurate:
            counts['within5'] += 1
            counts['ahead' if d>0 else 'behind'] += 1
        for band,item in choices.items():
            info = bands[band]
            covers = event['verified'] and item['low_m']<=truth<=item['high_m']
            info['covered'] += int(covers)
            info['all_covered'] = bool(covers and info['all_covered'] is not False)
            info['widths'].append(item['high_m']-item['low_m'])
            if item['direction']:
                info['directional'] += 1
                info['false_direction'] += int(d==0)
                info['correct_direction'] += int(correct)
                info['accurate_direction'] += int(accurate)
    return dict(counts,errors=errors,bias=bias,available=available,bands=bands)


def combine(records,spec):
    groups = defaultdict(dict)
    for r in records:
        if r['role'] not in ('test','fixed'):
            raise ValueError('evaluation data only')
        size = r['size'] if r['role']=='fixed' else 'continuous'
        group = groups[r['case'],size]
        key = r['seed'],r['name']
        if key in group:
            raise ValueError('duplicate record')
        group[key] = r
    for (case,size),group in groups.items():
        order = sorted(group)
        data = [group[k] for k in order]
        seeds = [k[0] for k in order]
        ref = np.array([assess(r,'raw',0,spec)['within5'] for r in data])/2.
        for method in POINTS:
            histories = [[assess(r,method,j,spec) for r in data] for j in range(len(HORIZONS))]
            for j,rows in enumerate(histories):
                result = dict(case=case,size=size,model=method,horizon_s=HORIZONS[j],
                              controls=len(data),n=2*len(data))
                result.update({k:sum(r[k] for r in rows) for k in COUNTS})
                result['responses'] = result['shifted_hits']+result['false']
                result['active_groups'] = sum(int(r['shifted_hits']+r['false']>0) for r in rows)
                actual = np.array([r['within5'] for r in rows])/2.
                result['delta_pp'],result['se_pp'] = paired(actual,ref,seeds)
                for field,label in [('errors','error_m'),('bias','magnitude_bias_m'),('available','delay_s')]:
                    values = [v for r in rows for v in r[field]]
                    result['median_'+label] = round(median(values),5) if values else ''
                for band in BANDS:
                    selected = [r['bands'][band] for r in rows]
                    result.update({band+'_'+k:sum(r[k] for r in selected) for k in INTERVALS})
                    widths = [w for r in selected for w in r['widths']]
                    result[band+'_median_width_m'] = round(median(widths),5) if widths else ''
                    result[band+'_joint'] = sum(int(all(h[i]['bands'][band]['all_covered'] for h in histories))
                                               for i in range(len(rows)))
                yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--role',choices=('test','fixed'),required=True)
    a = p.parse_args()
    save(a.out,combine(read(a.folder,a.role),load(a.model)))
