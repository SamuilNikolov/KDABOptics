"""Reconcile position-clock tables and the earlier optical cohorts. Standard library only."""
import csv
from itertools import product
from pathlib import Path


def read(path):
    with path.open(newline='',encoding='utf8') as f:
        return list(csv.DictReader(f))


def validate(row):
    text={'cohort','shot','sky','take','case','method','channel','width_sum_m'}
    v={k:int(x) for k,x in row.items() if k not in text}
    n=v['eligible']
    valid=n-v['conflict']
    def total(*keys):
        return sum(v[k] for k in keys)
    if (min(v.values())<0 or v['trials']!=256 or not v['suspect']<=n<=256
            or total('clear','alerts','unresolved')!=valid
            or total('positive','negative','wrong_sign','suspect_hits','shifted_clear',
                     'shifted_unresolved')!=2*valid
            or max(v[k] for k in ('positive','negative','covers','midpoint_near'))>valid
            or v['precise']>v['midpoint_near'] or not 0<=float(row['width_sum_m'])<1.e7):
        raise ValueError('inconsistent decision counts')
    return v


def verify(folder):
    def key(r):
        return r['cohort'],r['shot'],r['sky'],r['take']
    ref={key(r):r for r in read(folder/'timing_hints.csv')
         if r['case']=='fresh' and r['method']=='point'}
    cases=('fresh','jitter','missing','reset','mixed','other_key','receipt','restart',
           'silent_restart','false_valid','tight','loose','unbounded')
    modes=('blind','literal','independent','shared','required')
    rows=read(folder/'age_provenance.csv')
    table={(key(r),r['case'],r['method']):r for r in rows}
    if len(ref)!=29 or len(table)!=len(rows) or set(table)!=set(product(ref,cases,modes)):
        raise ValueError('age metadata manifest changed')
    for (base,case,mode),r in table.items():
        v=validate(r)
        baseline=int(ref[base]['eligible'])
        if (v['trusted']>v['usable'] or v['eligible']>baseline
                or (mode!='required' and v['eligible']!=baseline)):
            raise ValueError('unexpected exposure support')
        if mode=='required' and case in ('reset','unbounded','receipt','other_key') and v['eligible']:
            raise ValueError('missing or invalid late tags counted')
        if mode=='literal' and case in ('silent_restart','false_valid'):
            earlier='restart' if case=='silent_restart' else 'reset'
            cmp=table[base,earlier,mode]
            if any(cmp[k]!=r[k] for k in r if k not in ('case','trusted')):
                raise ValueError('numeric comparator used provenance')
        if mode=='shared':
            other=table[base,case,'independent']
            if float(r['width_sum_m'])>float(other['width_sum_m'])+1.e-5:
                raise ValueError('clock cancellation widened an interval')
    second=read(folder/'clock_crosscheck.csv')
    channels=('sparse','half','full','coarse','shared_fault','second_fault')
    checks=('fresh','jitter','mixed','false_valid','silent_restart','restart')
    index={(key(r),r['case'],r['channel'],r['require']):r for r in second}
    if len(index)!=len(second) or set(index)!=set(product(ref,checks,channels,'01')):
        raise ValueError('missing second-clock treatments')
    for (base,case,ch,req),r in index.items():
        primary=table[base,case,'shared']
        v=validate(r)
        if (int(primary['eligible'])!=v['original'] or v['conflict']!=v['vetoed']
                or not v['vetoed']<=v['tested']<=v['original']
                or v['eligible']!=v['tested' if req=='1' else 'original']
                or any(v[k]>int(primary[k]) for k in ('positive','negative','clear','alerts',
                                                       'shifted_clear','wrong_sign','unresolved'))):
            raise ValueError('second clock changed the primary decision')
        if ch=='shared_fault' and v['vetoed']:
            raise ValueError('identical upstream data disagreed')
        if case=='restart' and v['tested']:
            raise ValueError('joined evidence across a new clock generation')
    power=read(folder/'age_power.csv')
    shifts=(10,20,25,30,35,40,50,60,80,100,120)
    by={(r['cohort'],r['case'],r['method'],int(r['meters'])):r for r in power}
    axes=list(product(('six','earlier'),('fresh','jitter','mixed','missing','silent_restart',
                                        'false_valid'),('independent','shared','required')))
    if len(power)!=len(by) or set(by)!={(*a,m) for a in axes for m in shifts}:
        raise ValueError('incomplete displacement sweep')
    for a in axes:
        subset=[r for r in rows if (r['cohort'],r['case'],r['method'])==a]
        def total(k):
            return sum(int(r[k]) for r in subset)
        names=('positive','negative','both','both_precise')
        last=dict.fromkeys(names,0)
        for m in shifts:
            rec=by[(*a,m)]
            x={k:int(rec[k]) for k in names}
            finite=int(rec['finite'])
            if (int(rec['trials'])!=total('trials') or int(rec['eligible'])!=total('eligible')
                    or finite!=total('eligible')-total('conflict')
                    or any(x[k]<last[k] or x[k]>finite for k in names)
                    or x['both']>min(x['positive'],x['negative'])
                    or x['both']<x['positive']+x['negative']-finite
                    or x['both_precise']>x['both']
                    or (m==40 and any(x[k]!=total(k) for k in ('positive','negative')))
                    or (m>=30 and x['both_precise']!=total('precise'))):
                raise ValueError('displacement sweep inconsistent with primary evidence')
            last=x
    return len(rows),len(second),len(power)


if __name__=='__main__':
    print('Verified primary, cross-check and sweep rows',verify(Path(__file__).resolve().parents[1]/'docs/metrics'))
