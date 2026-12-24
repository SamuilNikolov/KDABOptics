"""Aggregate complete response pairs, retaining camera failures and silent controls."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import median

import numpy as np

from .late_trials import OFFSETS
from .sequence_data import names
from .transfer_eval import paired

RULES = ('motion','camera','repeat','guard')


def read(folder):
    start,count,cases,policies = json.loads((folder/'study.json').read_text())
    expected = {(n,c,m) for n in names('test') for c in cases for m in policies}
    for seed in range(start,start+count):
        seen = set()
        with gzip.open(folder/f'{seed}.gz','rt',encoding='utf8') as f:
            for line in f:
                r = json.loads(line)
                key = r['clip'],r['case'],r['policy']
                if r['seed']!=seed or key not in expected or key in seen:
                    raise ValueError('unexpected record')
                if set(r['rows'])!={'0','25','-25'}:
                    raise ValueError('unpaired arms')
                seen.add(key)
                yield r
        if seen!=expected:
            raise ValueError('incomplete seed')


def select(rows,rule):
    if rule not in RULES:
        raise ValueError('unknown rule')
    prev = None
    for row in rows:
        t,early,image,verified,distance,sigma,guard = row
        if rule=='motion':
            return t,early,True,distance
        if not image:
            continue
        if rule=='camera' or (rule=='guard' and guard):
            return t,early,verified,distance
        if rule=='repeat' and prev is not None:
            if .4<=t-prev[0]<=2.6 and distance*prev[4]>0:
                return t,early or prev[1],verified and prev[3],(distance+prev[4])/2.
        prev = row
    return None


def score(rows,rule):
    false = select(rows['0'],rule) is not None
    ans = dict(false=int(false),raw=0,wrong=0,signed=0,within5=0,ahead=0,behind=0,
               delays=[],errors=[])
    for d in (25,-25):
        hit = select(rows[str(d)],rule)
        if hit is None:
            continue
        t,early,verified,estimate = hit
        ans['raw'] += 1
        ans['wrong'] += int(not verified)
        if false or early or not verified or estimate*d<=0.:
            continue
        err = abs(estimate-d)
        ans['signed'] += 1
        ans['delays'].append(t)
        ans['errors'].append(err)
        if err<=5.:
            ans['within5'] += 1
            ans['ahead' if d>0 else 'behind'] += 1
    return ans


def summarize(records):
    groups = defaultdict(dict)
    for r in records:
        key = (r['seed'],r['clip'])
        for rule in RULES:
            counts = score(r['rows'],rule)
            for offset in ('all',OFFSETS[(r['seed']//3)%3]):
                cell = groups[r['case'],r['policy'],rule,offset]
                if key in cell:
                    raise ValueError('duplicate observation')
                cell[key] = counts,r['stats']
    for (case,policy,rule,offset),cell in groups.items():
        base = groups[case,'declared',rule,offset]
        if set(base)!=set(cell):
            raise ValueError('pair mismatch')
        order = sorted(cell)
        n = len(cell)
        ans = dict(case=case,policy=policy,rule=rule,offset=offset,controls=n,n=2*n)
        for k in ('false','raw','wrong','signed','within5','ahead','behind'):
            ans[k] = sum(v[0][k] for v in cell.values())
        for k in ('delays','errors'):
            vals = [z for v in cell.values() for z in v[0][k]]
            ans[k+'_p50'] = round(median(vals),5) if vals else ''
        for k in ('false','within5'):
            def values(group):
                return np.array([group[o][0][k] for o in order],float)/(1 if k=='false' else 2)
            ans[k+'_pp'],ans[k+'_se'] = paired(values(cell),values(base),[o[0] for o in order])
        for k in ('packets','used','matched','withheld'):
            ans[k] = sum(v[1][k] for v in cell.values())
        for k in ('error','wait'):
            total = sum(v[1][k] for v in cell.values())
            ans[k+'_ms'] = round(1000.*total/ans['used'],4) if ans['used'] else ''
        yield ans


def save(path,rows):
    table = list(rows)
    with path.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(table)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    save(args.out,summarize(read(args.folder)))
