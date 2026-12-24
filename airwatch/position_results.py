"""Audit exact-message matching and first camera responses at 1 Hz."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

import numpy as np

from .position_trials import START,COUNT,PROFILES,METHODS,STRATEGIES,views
from .position_trials import BRIDGE_START,BRIDGE_COUNT,MODES
from .receiver_results import save
from .transfer_eval import paired


def read(folder,start,count,bridge=False):
    modes = ('declared',*MODES) if bridge else STRATEGIES
    for seed in range(start,start+count):
        expected = {(c,m,n) for c in PROFILES for m in modes for n in views('test')}
        with gzip.open(folder/f'{seed}.gz','rt',encoding='utf8') as f:
            for row in map(json.loads,f):
                expected.remove((row['case'],row['mode'],row['clip']))
                if row['seed']!=seed or set(row['arms'])!={'0','25','-25'}:
                    raise ValueError('unpaired history')
                yield row
        if expected:
            raise ValueError('incomplete seed')


def score(row,method):
    flags = dict(false=int(method in row['arms']['0']),raw=0,bad_link=0,signed=0,within5=0,
                 ahead=0,behind=0,errors=[],delays=[])
    for shift in (25,-25):
        hit = row['arms'][str(shift)].get(method)
        if hit is None:
            continue
        delay,early,verified,distance = hit
        flags['raw'] += 1
        flags['bad_link'] += int(not verified)
        if flags['false'] or early or not verified or shift*distance<=0.:
            continue
        flags['signed'] += 1
        error = abs(distance-shift)
        flags['errors'].append(error)
        flags['delays'].append(delay)
        if error<=5.:
            flags['within5'] += 1
            flags['ahead' if shift>0 else 'behind'] += 1
    return flags


def summarize(records):
    groups = defaultdict(dict)
    for r in records:
        cell = groups[r['case'],r['mode']]
        key = r['seed'],r['clip']
        if key in cell:
            raise ValueError('duplicate observation')
        cell[key] = r
    for (case,mode),cell in sorted(groups.items()):
        baseline = groups[case,'declared']
        if set(baseline)!=set(cell):
            raise ValueError('unpaired policies')
        order = sorted(cell)
        stats = {k:sum(v[k] for v in cell.values()) for k in ('reports','used','ambiguous','same')}
        used = stats['used']
        stats['wrong'] = sum(v['wrong'] for v in cell.values()) if mode!='declared' else ''
        stats['mae_ms'] = round(1000.*sum(v['error'] for v in cell.values())/used,4) if used else ''
        if 'direct' in cell[order[0]]:
            stats['direct'] = sum(v['direct'] for v in cell.values())
            stats['wait_ms'] = round(1000.*sum(v['wait'] for v in cell.values())/used,4) if used else ''
        for method in METHODS:
            series = [score(cell[k],method) for k in order]
            refs = [score(baseline[k],method) for k in order]
            result = dict(case=case,mode=mode,method=method,controls=len(cell),n=2*len(cell),**stats)
            for field in ('false','raw','bad_link','signed','within5','ahead','behind'):
                result[field] = sum(s[field] for s in series)
            for k in ('false','within5'):
                def values(v):
                    return np.array([s[k] for s in v])/(1 if k=='false' else 2)
                result[k+'_pp'],result[k+'_se'] = paired(values(series),values(refs),[k[0] for k in order])
            for field,label in [('errors','median_error_m'),('delays','median_delay_s')]:
                xs = [v for s in series for v in s[field]]
                result[label] = round(median(xs),4) if xs else ''
            yield result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--start',type=int)
    p.add_argument('--count',type=int)
    p.add_argument('--bridge',action='store_true')
    a = p.parse_args()
    if a.start is None:
        a.start = BRIDGE_START if a.bridge else START
    if a.count is None:
        a.count = BRIDGE_COUNT if a.bridge else COUNT
    save(a.out,summarize(read(a.folder,a.start,a.count,a.bridge)))
