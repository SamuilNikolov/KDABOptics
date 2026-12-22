"""Reconcile fixed development vote repeats against individual runs and all 20 coat clips."""
import argparse
from itertools import product

from .decision_timeline import rows
from .material_trials import AIRFRAMES,COATS,PASSES
from .score import table
from .weather_data import ROOT


RUNS = {'SeedStart812':('811','812'),'SeedStartA813':('811','813'),
        'SeedStartB813':('812','813'),'SeedStartAll813':('811','812','813')}
ARMS = ('Control','Contour')
METHODS = ('any_unopposed','all_leaders','majority','unanimous','strict_until_1.5','strict_until_3')
COUNTS = tuple(role+'_'+state for role in ('target','secondary')
               for state in ('correct','wrong','abstain','missed'))+('edge_calls','duplicate_calls','unexplained_calls')
EXTRAS = ('all_correct','repeat_changes','paint_changes')


def reconcile(total,items):
    expected = set(product(AIRFRAMES,PASSES,COATS))
    if set(items)!=expected:
        raise ValueError('expected every finish of each maneuver')
    for item in items.values():
        if any(int(item[k])<0 for k in COUNTS) or sum(int(item[k]) for k in COUNTS[:4])!=540:
            raise ValueError('invalid exposure counts')
    if any(int(total[k])!=sum(int(item[k]) for item in items.values()) for k in COUNTS):
        raise ValueError('summary and clip results differ')
    if sum(int(total[k]) for k in COUNTS[4:8])!=8310:
        raise ValueError('unexpected secondary projection count')
    rates = {key:int(item['target_correct']) for key,item in items.items()}
    best_possible = sum(min(rates[a,p,c] for c in COATS) for a,p in product(AIRFRAMES,PASSES))
    guaranteed = sum(max(0,sum(rates[a,p,c] for c in COATS)-4*540) for a,p in product(AIRFRAMES,PASSES))
    if not guaranteed<=int(total['all_correct'])<=best_possible:
        raise ValueError('impossible joint coverage')
    if not 0<=int(total['repeat_changes'])<=2160 or not 0<=int(total['paint_changes'])<=6480:
        raise ValueError('invalid livery counts')
    worst = min(rates,key=lambda k:(rates[k],k))
    return dict(worst_clip='_'.join(worst),worst_correct=rates[worst],
                **{c:sum(n for k,n in rates.items() if k[-1]==c) for c in COATS})


def select(folder,filename,methods,keys):
    selected = {}
    for r in rows(folder,filename):
        if r['rule']!='raw' or r['method'] not in methods:
            continue
        key = tuple(r[k] for k in keys)
        if key in selected:
            raise ValueError('duplicate result')
        selected[key] = r
    return selected


def report(root=ROOT):
    checks = {}
    geometry = {}
    for name,seeds in RUNS.items():
        labels = seeds+METHODS
        keys = ('arm','method')
        totals = select(root/name,'summary.csv',labels,keys)
        clips = select(root/name,'clips.csv',labels,keys+('actor','phase','coat'))
        if (set(totals)!=set(product(ARMS,labels)) or
                set(clips)!=set(product(ARMS,labels,AIRFRAMES,PASSES,COATS))):
            raise ValueError('missing method or unexpected clip')
        for (arm,label),total in totals.items():
            batch = {k[2:]:v for k,v in clips.items() if k[:2]==(arm,label)}
            detail = reconcile(total,batch)
            for k,v in batch.items():
                signature = (int(v['target_missed']),int(v['secondary_missed']),sum(int(v[s]) for s in COUNTS[4:8]))
                if geometry.setdefault(k,signature)!=signature:
                    raise ValueError('different localized exposures')
            if label in seeds:
                signature = total,batch
                if checks.setdefault((arm,label),signature)!=signature:
                    raise ValueError('individual results changed between repeats')
            yield dict(seeds=' '.join(seeds),**total,**detail)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    if not a.name.isidentifier() or (ROOT/a.name).exists():
        p.error('use a fresh local destination')
    result = list(report())
    folder = ROOT/a.name
    folder.mkdir()
    table(folder/'summary.csv',result)
    for row in result:
        if row['method']=='strict_until_3':
            print(*(row[k] for k in ('seeds','arm','target_correct','target_wrong','worst_clip','worst_correct')))
