"""Describe consecutive assigned errors in completed paired replays without running inference."""
import argparse
from collections import defaultdict
import csv
from math import isfinite

from .paired_report import ROLES,report
from .reserve_audit import checked_records
from .reserve_protocol import DEST,bind
from .reserve_run import verified
from .score import table
from .weather_data import ROOT


def runs(clock,indices):
    """Use actual exposure order and the first-to-last timestamp span of each run."""
    if not indices or len(indices)!=len(set(indices)):
        raise ValueError('expected distinct error frames')
    failed = set(indices)
    rows = []
    last = None
    current = []
    for i,t in clock:
        if not isfinite(t) or (last and (last[0]>=i or last[1]>=t)):
            raise ValueError('unordered exposure clock')
        if current and (i not in failed or t-last[1]>.1+1.e-8):
            rows.append(current)
            current = []
        if i in failed:
            current.append((i,t))
            failed.remove(i)
        last = i,t
    if failed:
        raise ValueError('unmatched error frame')
    if current:
        rows.append(current)
    return [dict(first=p[0][0],last=p[-1][0],n=len(p),span_ms=round(1000*(p[-1][1]-p[0][1]),3))
            for p in rows]


def analyze(folder,plan,index):
    report(folder,plan,index)
    files = checked_records(folder,index)
    ledger = folder/'audit'/'errors.csv'
    if not ledger.exists():
        return []
    groups = defaultdict(list)
    with ledger.open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['role'] in ROLES:
                key = tuple(r[k] for k in ('clip','arm','role','reference','predicted'))
                groups[key].append(int(r['frame']))
    results = []
    for (clip,arm,role,ref,pred),indices in sorted(groups.items()):
        file,identity,expected = files[clip,arm]
        frames,checksum = verified(file,identity)
        if checksum!=expected:
            raise ValueError('changed observations')
        clock = [(r['frame'],r['t']) for r in frames]
        for row in runs(clock,indices):
            results.append(dict(clip=clip,arm=arm,role=role,reference=ref,predicted=pred,**row))
    return results


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('token')
    p.add_argument('name')
    a = p.parse_args()
    dest = ROOT/a.name
    if not (DEST/'audit'/'receipt.json').is_file() or not a.name.isidentifier() or dest.exists():
        p.error('need a completed audit and a fresh output')
    result = analyze(DEST,*bind(a.token))
    if result:
        dest.mkdir()
        table(dest/'episodes.csv',result)
    print('Assigned errors',sum(r['n'] for r in result),'runs',len(result))
