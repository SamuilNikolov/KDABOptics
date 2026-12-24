"""Paired Monte Carlo uncertainty for first 25 m responses to asynchronous clocks."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness_trials import clips,draw
from .late_trials import replay,OFFSETS
from .latency_study import first

MODES = ('smooth_wait','filter_wait','eager')
CONDITIONS = ('step','noisy','reference_jump')
METRICS = ('false','signed','within5','ahead5','behind5')


def paired(rows,method):
    hits = {int(s):first(seq,{}).get(method) for s,seq in rows.items() if int(s) in (0,-25,25)}
    false = int(hits[0] is not None)
    good,accurate = [],[]
    for shift in (25,-25):
        h = hits[shift]
        ok = bool(h and not false and not h[1] and h[4][1]*shift>0 and
                  (method=='bias' or h[2]=='verified'))
        good.append(int(ok))
        accurate.append(int(ok and abs(h[4][1]-shift)<=5.))
    return np.array([false,sum(good)/2.,sum(accurate)/2.,*accurate])


def se(strata):
    """Equally weighted clip by relative-onset strata, preserving both signs per history."""
    x = np.asarray(strata,dtype=float)
    if x.ndim!=3 or x.shape[1]<2 or not np.isfinite(x).all():
        raise ValueError('expected balanced repeated strata')
    return np.sqrt(x.var(axis=1,ddof=1).sum(axis=0)/x.shape[1])/len(x)


def compare(samples):
    for p in CONDITIONS:
        for method in ('bias','joint'):
            base = np.asarray(samples[p,method,MODES[0]])
            for m in MODES:
                mat = np.asarray(samples[p,method,m])
                means = 100.*mat.mean(axis=(0,1))
                diffs = 100.*(mat-base)
                output = zip(METRICS,means,diffs.mean(axis=(0,1)),se(diffs),strict=True)
                for metric,mean,diff,error in output:
                    n = mat.shape[0]*mat.shape[1]*(2 if metric in ('signed','within5') else 1)
                    yield dict(condition=p,method=method,policy=m,metric=metric,hits=round(n*mean/100.),
                               n=n,percent=round(mean,5),vs_smooth_pp=round(diff,5),paired_se_pp=round(error,5))


def run(folder,start,count):
    fleet = Fleet()
    result = defaultdict(lambda:defaultdict(list))
    for seed in range(start,start+count):
        for name in sorted(clips()):
            scene = draw(name,seed,folder,fleet)
            group = (name,OFFSETS[(seed//3)%3])
            for p,r,*_ in replay(scene,name,seed,MODES,CONDITIONS):
                for method in ('bias','joint'):
                    result[p,method,r['profile']][group].append(paired(r['rows'],method))
        print('Completed',seed,flush=True)
    yield from compare({k:[v[g] for g in sorted(v)] for k,v in result.items()})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--first',type=int,default=750000)
    parser.add_argument('--count',type=int,default=27)
    a = parser.parse_args()
    if a.out.exists() or a.count%9 or a.count<9:
        parser.error('expected fresh output and positive multiple of nine seeds')
    rows = list(run(a.cache,a.first,a.count))
    with a.out.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
