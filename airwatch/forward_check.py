"""Validate the public velocity-study counts and display the planned comparison.

This file intentionally uses just the standard library. It can be run without
the simulator, camera recordings, outcome checkpoints or training packages.
"""
import argparse
import csv
from itertools import product
import math
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/forward_final.csv'
CONFIRM = 23040
BLOCK = 18
VIEWS = 10
SIZES = ('10','15','20','25','40','60')
METHODS = ('raw','slope','weak','optical','combined','agree','blend',
           'soft','select','cautious','benefit','shrink')
PRIMARY = ('large_bias','step','drift')
CASES = (*PRIMARY,'stable','recovery','burst','shared','dense','slow','small_bias',
         'jitter','state_age','coupled')
COUNTS = ('n','controls','false','eligible','accurate','ahead','behind','sign_loss','gained','lost')
MEANS = ('mean_error_m','mean_signed_error_m')
RATES = ('pp','se_pp','combined_pp','combined_se_pp')
FIELDS = ('first','stop','case','size','model','horizon_s','blocks',*COUNTS,*RATES,*MEANS)


def number(value):
    x = float(value)
    if not math.isfinite(x):
        raise ValueError('non-finite value')
    return x


def verify(rows,confirm=CONFIRM):
    data = {}
    for row in rows:
        if set(row)!=set(FIELDS) or None in row.values():
            raise ValueError('invalid columns')
        k = (int(row['first']),row['case'],str(row['size']),row['model'],number(row['horizon_s']))
        if k in data:
            raise ValueError(f'duplicate row {k}')
        v = {name:int(row[name]) for name in (*COUNTS,'stop','blocks')}
        v.update({name:number(row[name]) for name in RATES})
        v.update({name:number(row[name]) if row[name]!='' else None for name in MEANS})
        data[k] = v
    if not data:
        raise ValueError('empty study')
    stop = next(iter(data.values()))['stop']
    if stop<2*BLOCK or stop%BLOCK or confirm<=0 or confirm%BLOCK:
        raise ValueError('invalid block boundary')
    starts = [0,confirm] if stop-confirm>=2*BLOCK else [0]
    expected = set(product(starts,CASES,(*SIZES,'all'),METHODS,(0.,3.5)))
    if data.keys()!=expected:
        raise ValueError('unexpected or missing study cells')
    for key,v in data.items():
        start,case,size,method,h = key
        n = (stop-start)*VIEWS//(1 if size=='all' else len(SIZES))
        if (v['stop']!=stop or BLOCK*v['blocks']!=stop-start or
                v['controls']!=n or v['n']!=2*n or any(v[k]<0 for k in COUNTS)):
            raise ValueError(f'wrong denominators {key}')
        raw = data[start,case,size,'raw',h]
        combined = data[start,case,size,'combined',h]
        if (v['false']!=raw['false'] or v['eligible']!=raw['eligible']
                or not v['accurate']+v['sign_loss']<=v['eligible']<=2*(n-v['false'])
                or max(v['ahead'],v['behind'])>n-v['false']
                or v['ahead']+v['behind']!=v['accurate']
                or v['gained']>v['accurate'] or v['lost']>raw['accurate']
                or raw['accurate']+v['gained']-v['lost']!=v['accurate']
                or (method=='raw' and (v['gained'] or v['lost']))):
            raise ValueError(f'inconsistent paired counts {key}')
        for base,prefix in ((raw,''),(combined,'combined_')):
            delta = 100.*(v['accurate']-base['accurate'])/v['n']
            se = v[prefix+'se_pp']
            if abs(v[prefix+'pp']-delta)>.0000051 or se<0 or (v is base and se!=0):
                raise ValueError(f'inconsistent paired effect {key}')
        if any((v[name] is not None)!=bool(v['eligible']) for name in MEANS):
            raise ValueError(f'inconsistent error denominator {key}')
        if v['eligible'] and abs(v['mean_signed_error_m'])>v['mean_error_m']+.00011:
            raise ValueError(f'inconsistent mean error {key}')
        if size=='all':
            parts = [data[start,case,s,method,h] for s in SIZES]
            if any(v[k]!=sum(u[k] for u in parts) for k in COUNTS):
                raise ValueError(f'pooled count mismatch {key}')
            if v['eligible']:
                for name in MEANS:
                    avg = sum(u['eligible']*(u[name] or 0.) for u in parts)/v['eligible']
                    if abs(avg-v[name])>.00011:
                        raise ValueError(f'pooled error mismatch {key}')
    return data


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows = csv.DictReader(f)
        if len(rows.fieldnames or [])!=len(FIELDS):
            raise ValueError('invalid header')
        return verify(rows)


def describe(data):
    yield f'Checked {len(data):,} rows'
    for start in sorted({k[0] for k in data}):
        v = data[start,PRIMARY[0],'all','raw',3.5]
        name = 'Confirmation' if start else 'Exploratory'
        yield (f"{name} [{start}, {v['stop']}) at +3.5 s, {v['n']:,} shifted histories "
               f"and {v['controls']:,} controls per condition")
        yield 'condition    raw     combined  cautious    vs raw (pp, SE)    vs combined (pp, SE)    false'
        for case in PRIMARY:
            raw,combined,cautious = [data[start,case,'all',m,3.5] for m in ('raw','combined','cautious')]
            v = cautious
            yield (f"{case:<11} {raw['accurate']:7,d} {combined['accurate']:9,d} {v['accurate']:9,d} "
                   f"  {v['pp']:+8.3f} {v['se_pp']:6.3f}         "
                   f"{v['combined_pp']:+8.3f} {v['combined_se_pp']:6.3f}        {v['false']:,}")


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('table',type=Path,nargs='?',default=DEFAULT)
    a = p.parse_args()
    print(*describe(read(a.table)),sep='\n')
