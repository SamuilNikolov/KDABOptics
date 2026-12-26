"""Same decisions, same epochs, different camera sampling densities."""
import argparse
from collections import defaultdict
from datetime import datetime
from itertools import groupby
from pathlib import Path
import time

import numpy as np

from flight import Fleet
from .age_exposures import ADDITIONAL,Exposures,MODES,evaluate
from .age_results import ratio
from .age_transfer_trials import FIRST,N,read
from .freshness_trials import draw
from .receiver_results import save
from .revision_trials import clips


def trials(source,cache,stop=None,extended=False):
    fleet = Fleet()
    for (seed,name),rows in groupby(source,key=lambda r:(r['seed'],r['name'])):
        if stop and stop():
            raise TimeoutError('stopped before the next recording')
        camera = Exposures(draw(name,seed,cache,fleet)[5])
        for row in rows:
            events = row['events']
            sign = -1. if row['direction']=='onset' else 1.
            def good(key):
                e = events[key]
                return bool(e and not e['early'] and e['verified'] and sign*e['first']['estimate']>0.)
            pair = good('age') and good('spatial')
            clean = good('spatial') and events['control'] is None
            for j,h in ((0,0.),(2,3.5)):
                results = {k:evaluate(e['first'],e['updates'][j],e['audit'],camera,extended) if e else None
                           for k,e in events.items()}
                linked = pair and results['age'] is not None and results['spatial'] is not None
                counts = dict(n=1,pairs=int(pair),linked=int(linked),
                              active=sum(e is not None for e in events.values()),
                              supported=sum(e is not None for e in results.values()),
                              sparse=sum(e['sparse'] for e in results.values() if e),
                              dense=sum(e['dense'] for e in results.values() if e))
                for method in MODES+ADDITIONAL if extended else MODES:
                    def call(key):
                        return bool(results[key] and results[key]['scores'][method]>1.e-7)
                    outcomes = dict(**counts,fp=int(linked and call('age')),
                                    tp=int(linked and call('spatial')),
                                    age_called=int(call('age')),control_called=int(call('control')),
                                    spatial_called=int(clean and call('spatial')))
                    yield seed,row['case'],row['direction'],h,method,outcomes


def summary(records,first=FIRST,count=N,extended=False):
    groups = defaultdict(lambda:defaultdict(lambda:defaultdict(int)))
    for seed,case,direction,h,model,result in records:
        group = groups[case,direction,h,model][seed]
        for key,val in result.items():
            group[key] += val
    for (case,direction,h,model),cluster in sorted(groups.items()):
        if set(cluster)!=set(range(first,first+count)) or any(
                v['n']!=len(clips('test')) for v in cluster.values()):
            raise ValueError('missing timing group')
        def values(group,key):
            return np.array([group[s][key] for s in sorted(cluster)])
        out = dict(case=case,direction=direction,horizon_s=h,model=model,seeds=count)
        out.update({k:int(values(cluster,k).sum()) for k in next(iter(cluster.values()))})
        n = values(cluster,'linked')
        def difference(group):
            return .5*(values(group,'tp')-values(group,'fp'))
        delta = difference(cluster)
        out['balanced_pct'],out['balanced_se_pp'] = ratio(n/2.+delta,n)
        refs = ('velocity','sparse','spline')
        if extended:
            refs += ('spline_sparse','spline_dense','sparse_boost')
        for ref in refs:
            contrast = delta-difference(groups[case,direction,h,ref])
            out['vs_'+ref+'_pp'],out['vs_'+ref+'_se_pp'] = ratio(contrast,n)
        yield out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--replication',action='store_true',help='use fresh replication tapes and weight controls')
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    def stop():
        return (time.time()>=a.until.timestamp() or (a.folder/'STOP').exists()
                or (a.folder.parent/'STOP').exists())
    if a.replication:
        from .age_replication import SETS,read as replication
        _,first,n = SETS['replicate']
        source = trials(replication(a.folder,'replicate'),a.cache,stop,extended=True)
        save(a.out,summary(source,first,n,extended=True))
    else:
        save(a.out,summary(trials(read(a.folder),a.cache,stop)))
