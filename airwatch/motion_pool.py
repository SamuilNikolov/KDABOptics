"""Keep alternative motion candidates for a separate exploratory gate comparison."""
import argparse
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coherence_run as run
from . import ray_path
from .epoch_shift import abrupt
from .freshness_trials import score


CASES = ('step','shared','state_age','clear','severe')
GATES = ('reference','z34','z28','relaxed_contrast')
FIELDS = ('active','early','link','latency','speed','raw','sigma','z')
START = run.CAL_END
CAL_STOP = START+72
STOP = CAL_STOP+180
MAX_ROWS = 32


def level(row):
    if '4.4' in row['candidates']:
        return 0
    if '3.4' in row['candidates']:
        return 1
    if '2.8' in row['candidates']:
        return 2
    if row['change'] and abrupt(row['change'],2.8):
        return 3
    return None


class Candidates(ray_path.PathMonitor):
    # The original scheduler calls these hooks. No detector feedback from
    # injected truth or preselected gate variants enters proposal generation.
    closed = False
    initial = None

    def __init__(self):
        super().__init__()
        self.events = []

    def push(self,fix,camera,now):
        row = super().push(fix,camera,now)
        gate = level(row)
        if gate is None:
            return row
        m = row['change']
        if gate==0:
            accept = 'path_level' in row['path_checks']
        else:
            features = ray_path.features(self.buffer,list(self.rays),m['before'],m['estimate_m'])
            check = dict(path=features,candidates={'4.4':{'motion':m['estimate_m']}})
            accept = 'path_level' in ray_path.decide(check)
        if accept:
            self.events.append((gate,fix.t,fix.arrival,now,row))
        return row


def collect(scene,name,seed,size,record,reference):
    case,onset,source,selected,truth = record
    agents = []
    def factory():
        agent = Candidates()
        agents.append(agent)
        return agent
    run.base.sample(scene,source,selected,truth,onset,size,case,seed,name,factory=factory)
    # Scoring labels only enter here, after all proposals have been frozen.
    pulse = {key:source['pulse'][truth[i]] for i,key in selected.items()}
    result = np.zeros((3,MAX_ROWS,1+len(FIELDS)),dtype='<f4')
    for arm,agent in enumerate(agents):
        if len(agent.events)>MAX_ROWS:
            raise ValueError('too many recorded events')
        for j,(gate,t,arrival,now,row) in enumerate(agent.events):
            check = dict(row,t=scene[2][0]['t']+7.,alert=True)
            verified = score(scene,[check],'clean',0)['identity']=='verified'
            m = row['change']
            result[arm,j] = (gate,1,pulse[t,arrival]<onset,verified,now-onset,
                             m['speed_mps'],m['estimate_m'],m['sigma_m'],abs(m['z']))
        if case=='severe_clear' and reference is None:
            # This extra stress profile has no original reference in the
            # frozen study. Its paired severe-onset replay is checked separately.
            continue
        original = result[arm,result[arm,:,0]==0,1:]
        actual = original[0] if len(original) else np.zeros(len(FIELDS))
        if not np.array_equal(actual,reference[arm,0,[run.FIELDS.index(k) for k in FIELDS]]):
            raise ValueError('first reference event differs')
    return result


def generate(folder,cache,end,until):
    if not START<end<=STOP<=run.BLIND_START or (end-START)%18:
        raise ValueError('expected complete exploratory timing blocks')
    run.verify(folder)
    fleet = run.base.Fleet()
    out = np.zeros((end-START,len(run.base.VIEWS),len(CASES),3,MAX_ROWS,len(FIELDS)+1),dtype='<f4')
    for index in range(START,end):
        seed,size = run.schedule(index)
        original = run.load_one(folder/f'{index:06d}.npz',index)
        for j,name in enumerate(run.base.VIEWS):
            scene = run.base.draw(name,seed,cache,fleet)
            remaining = set(CASES)
            for record in run.variants(scene,name,seed):
                if time.time()>=until or run.stopped(folder):
                    raise InterruptedError('requested stop')
                case = record[0]
                if case not in CASES:
                    continue
                remaining.remove(case)
                out[index-START,j,CASES.index(case)] = collect(
                    scene,name,seed,size,record,original[j,run.CASES.index(case)])
            if remaining:
                raise ValueError('missing conditions')
        if (index+1)%18==0:
            print('Verified motion replay through',index,flush=True)
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--end',type=int,default=STOP)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    records = generate(a.folder,a.cache,a.end,a.until.timestamp())
    with a.output.open('xb') as f:
        np.savez_compressed(f,rows=records,start=START,end=a.end,fields=FIELDS,gates=GATES,cases=CASES)
