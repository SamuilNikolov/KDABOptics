"""Sweep permitted unknown clock changes on already fitted camera events."""
import argparse
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from .revision_model import load,tolerance

BUDGETS = (0,50,100,150,250,400,640)


def points(record,ms,spec):
    def passes(event):
        return bool(event and 1000.*tolerance(event['first'],event['updates'][0],spec)>ms)
    false = passes(record['arms']['0'])
    counts = dict(false=int(false),alerts=0,bad_direction=0,wrong_link=0,signed=0,
                  within5=0,ahead=0,behind=0)
    speeds,margins = [],[]
    for sign in ('1','-1'):
        r = record['arms'][sign]
        if not passes(r):
            continue
        counts['alerts'] += 1
        counts['wrong_link'] += int(not r['verified'])
        target = record['size']*int(sign)
        m = r['first']['estimate']
        if target*m<=0.:
            counts['bad_direction'] += 1
        if r['early'] or false or target*m<=0. or not r['verified']:
            continue
        counts['signed'] += 1
        speeds.append(r['first']['speed'])
        margins.append(1000.*tolerance(r['first'],r['updates'][0],spec))
        if abs(m-target)<=5.:
            counts['within5'] += 1
            counts['ahead' if m>0. else 'behind'] += 1
    return counts,speeds,margins


def sweep(records,spec):
    from .transfer_eval import paired
    groups = defaultdict(list)
    for r in records:
        if r['role']!='fixed':
            raise ValueError('expected evaluation split')
        if r['case'] not in ('step','recovery','shared','late'):
            continue
        for family in ('all',r['name'].rsplit('_',1)[-1]):
            groups[r['case'],r['size'],family].append(r)
    for (case,size,family),group in sorted(groups.items()):
        if len({(r['seed'],r['name']) for r in group})!=len(group):
            raise ValueError('duplicate timing history')
        ref = [points(r,0,spec)[0] for r in group]
        for ms in BUDGETS:
            out = dict(case=case,size=size,aircraft=family,ms=ms,controls=len(group),n=2*len(group))
            stats,speeds,margins = zip(*(points(r,ms,spec) for r in group))
            for k in stats[0]:
                out[k] = sum(s[k] for s in stats)
            for field in ('within5','false'):
                def values(records):
                    return np.array([x[field] for x in records])/(2 if field=='within5' else 1)
                out[field+'_pp'],out[field+'_se'] = paired(
                    values(stats),values(ref),[r['seed'] for r in group])
            for name,data in [('speed_mps',speeds),('margin_ms',margins)]:
                samples = [y for seq in data for y in seq]
                out[name] = round(median(samples),3) if samples else ''
            yield out


if __name__=='__main__':
    from .receiver_results import save
    from .revision_trials import read
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,sweep(read(a.folder,'fixed'),load(a.model)))
