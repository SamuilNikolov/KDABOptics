"""Instrument first-response availability on a fixed exploratory subset only."""
import argparse
from collections import Counter
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coherence_run as run
from .epoch_shift import abrupt


STAGES = ('no_reports','no_fit','not_abrupt','fails_contrast','below_44',
          'no_path','fails_path','fails_level','candidate')
CASES = ('step','shared','state_age','severe')


def reached(row):
    if 'path_level' in row['path_checks']:
        return 8
    if 'path' in row['path_checks']:
        return 7
    if row['path'] is not None:
        return 6
    if '4.4' in row['candidates']:
        return 5
    if row['candidates']:
        return 4
    if row['change'] and abrupt(row['change'],2.8):
        return 3
    return 2 if row['change'] else 1


class Traced(run.base.Capture):
    stage = 0

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        self.stage = max(self.stage,reached(row))
        return row


def sample(scene,name,seed,size,record,expected):
    case,start,data,selected,truth = record
    agents = []
    def factory():
        a = Traced()
        agents.append(a)
        return a
    result = run.base.sample(scene,data,selected,truth,start,size,case,seed,name,
                             factory=factory,audit=run.history)
    stages = []
    for i,key in enumerate(('0','1','-1')):
        event = result[key]
        stage = agents[i].stage
        if (stage==8)!=bool(event) or not np.array_equal(run.outcome(event),expected[i]):
            raise ValueError('trace changed original outcome')
        stages.append(STAGES[stage])
    return stages


def study(folder,cache,end,until):
    if not run.CAL_END<end<=run.BLIND_START or (end-run.CAL_END)%18:
        raise ValueError('only complete exploration blocks')
    run.verify(folder)
    fleet = run.base.Fleet()
    groups = {}
    for index in range(run.CAL_END,end):
        expected = run.load_one(folder/f'{index:06d}.npz',index)
        seed,size = run.schedule(index)
        for j,name in enumerate(run.views(index)):
            scene = run.base.draw(name,seed,cache,fleet)
            for record in run.variants(scene,name,seed):
                if time.time()>=until or run.stopped(folder):
                    raise InterruptedError('requested stop')
                case = record[0]
                if case not in CASES:
                    continue
                stages = sample(scene,name,seed,size,record,expected[j,run.CASES.index(case)])
                for arm,stage in zip(('control','forward','backward'),stages,strict=True):
                    for scope in ('all',str(size)):
                        groups.setdefault((case,arm,scope),Counter())[stage] += 1
        if (index+1)%18==0:
            print('Verified through batch',index,flush=True)
    if len(groups)!=len(CASES)*3*7:
        raise ValueError('missing strata')
    for (case,arm,scope),counts in groups.items():
        n = (end-run.CAL_END)*len(run.base.VIEWS)//(1 if scope=='all' else 6)
        if sum(counts.values())!=n:
            raise ValueError('incomplete instrumentation')
        yield dict(case=case,arm=arm,shift_m=scope,n=n,**{s:counts[s] for s in STAGES})


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--end',type=int,default=360)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    data = list(study(a.folder,a.cache,a.end,a.until.timestamp()))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
