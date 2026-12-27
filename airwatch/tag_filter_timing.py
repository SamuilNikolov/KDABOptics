"""Score only the simulated measurement timestamps before optical association."""
import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import tag_filter_trials as study
from .age_results import ratio
from .freshness import Fix
from .freshness_trials import timeline
from .receiver_results import save


def phases(dt):
    return dict(all=np.ones(len(dt),bool),before=dt<0.,
                transition=(dt>=0.)&(dt<2.),after=dt>=2.)


def evaluate(scene,name,seed):
    bank = {c:(t,keep,lookup,args)
            for c,t,_,keep,lookup,args in study.conditions(scene,name,seed)}
    switch,_,lookup,args = bank['onset']
    selected = bank['outage'][1]
    pulse,actual,noise = args[:3]
    sample = actual-.45*(pulse>=switch)
    end = scene[2][0]['t']+16.
    selected_mask = {}
    for sigma,rule in study.CASES:
        stamps = study.filtered(selected,lookup,sample+.001*sigma*noise,rule)
        packets = {i:(Fix(epoch,arrival,None,.6),None)
                   for i,(epoch,arrival) in selected.items() if np.isfinite(stamps[lookup[i]])}
        released = [lookup[i] for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1)
                    if now<=end]
        if released!=selected_mask.setdefault(sigma,released):
            raise ValueError('timestamp filter changed release set')
        dt = pulse[released]-switch
        errors = 1000.*(stamps[released]-sample[released])
        for phase,take in phases(dt).items():
            yield (sigma,rule,phase),errors[take]


def summarize(records):
    for (sigma,rule,phase),items in records.items():
        direct = records[sigma,'direct',phase]
        def group(values):
            return np.array([abs(v).sum() for v in values]).reshape(10,-1).sum(1)
        count = np.array([len(v) for v in items]).reshape(10,-1).sum(1)
        if any(len(a)!=len(b) for a,b in zip(items,direct,strict=True)):
            raise ValueError('unpaired timestamps')
        gain,se = ratio(group(direct)-group(items),100.*count)
        errors = np.concatenate(items)
        yield dict(jitter_ms=sigma,filter=rule,phase=phase,released=len(errors),
                   mae_ms=round(float(abs(errors).mean()),4),
                   bias_ms=round(float(errors.mean()),4),
                   p90_ms=round(float(np.percentile(abs(errors),90)),4),
                   reduction_ms=gain,reduction_se=se)


def results(cache,folder,deadline):
    role,start,n = study.SETS['test']
    records = defaultdict(list)
    fleet = study.Fleet()
    for seed in range(start,start+n):
        if time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists():
            raise RuntimeError('timing study stopped')
        for name in study.clips(role):
            scene = study.draw(name,seed,cache,fleet)
            for key,v in evaluate(scene,name,seed):
                records[key].append(v)
    yield from summarize(records)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    save(a.out,results(a.cache,a.folder,a.until.timestamp()))
