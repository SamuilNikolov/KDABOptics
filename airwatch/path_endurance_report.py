"""Check complete zero-displacement runs before calculating episode rates."""
import argparse
from collections import defaultdict
from itertools import product
import json
from pathlib import Path
from statistics import stdev

from flight import Fleet
from .freshness_trials import signature
from .path_endurance import CASES,START,METHODS,design
from .receiver_results import save

SCREENS = ('motion',*METHODS)


def validate(row,seed,periods):
    if row['seed']!=seed or row['digest']!=signature(row['records']):
        raise ValueError('invalid endurance checkpoint')
    left = set(product(periods,CASES))
    for r in row['records']:
        left.remove((r['name'],r['case']))
        if (r['duration']!=periods[r['name']] or set(r['counts'])!=set(SCREENS)
                or not 0<=r['fits']<=r['released']<=r['duration']):
            raise ValueError('duration or schema mismatch')
        for calls,episodes in r['counts'].values():
            if not 0<=episodes<=calls<=r['counts']['motion'][0]<=r['fits'] or bool(calls)!=bool(episodes):
                raise ValueError('invalid episode count')
    if left:
        raise ValueError('incomplete seed')


def summarize(folder,count):
    if count<2 or json.loads((folder/'study.json').read_text())!=design():
        raise ValueError('expected matching study and multiple complete repetitions')
    periods = {k:int(v['period']) for k,v in Fleet().info.items()}
    data = defaultdict(list)
    for seed in range(START,START+count):
        row = json.loads((folder/f'{seed}.json').read_text())
        validate(row,seed,periods)
        for trial in row['records']:
            for view in ('all',trial['name']):
                data[trial['case'],view].append((seed,trial))
    for (case,view),group in sorted(data.items()):
        duration = sum(r['duration'] for _,r in group)
        for method in SCREENS:
            by_seed = defaultdict(int)
            for seed,r in group:
                by_seed[seed] += r['counts'][method][1]
            episodes = sum(by_seed.values())
            hourly = 3600./duration
            yield dict(case=case,aircraft=view,method=method,seeds=count,circuits=len(group),
                       seconds=duration,released=sum(r['released'] for _,r in group),
                       fits=sum(r['fits'] for _,r in group),
                       any_response=sum(int(r['counts'][method][0]>0) for _,r in group),
                       calls=sum(r['counts'][method][0] for _,r in group),episodes=episodes,
                       per_hour=round(episodes*hourly,6),
                       mcse_per_hour=round(stdev(by_seed.values())*count**.5*hourly,6))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=64)
    args = p.parse_args()
    save(args.output,summarize(args.folder,args.count))
