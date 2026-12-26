"""Generate prefix-only receipt histories alongside first 1 Hz optical responses."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,normalize,signature
from .late_trials import OFFSETS
from .latency_run import exclusive,save
from .position_bridge import dispatch
from .position_join import Observation
from .revision_trials import clips,sample

SPLITS = dict(train=(792000,18),test=(793008,54))
CASES = ('normal','queue','clear','renewal','renewal_queue','renewal_clear','wander',
         'wander_queue','missed','missed_queue','state_age','alias')
PINNED = ('pulse_trials','position_bridge','position_join','revision_trials','track_revision',
          'epoch_shift','epoch_bias','ray_change','ray_path','freshness','freshness_trials')


def schedule(scene,name,seed):
    """One 1 Hz API and one nominal 2 Hz receiver. Draws paired across scenarios."""
    rng = np.random.default_rng(int(signature(['pulse_clock',name,seed])[:16],16))
    start = scene[2][0]['t']
    switch = start+rng.uniform(5.,8.5)
    delay = rng.uniform(.16,.64)
    onset = switch+OFFSETS[(seed//3)%3]
    pos = scene[0]
    n = 56
    phase = rng.uniform(0.,.5)
    base = start-5.+phase+np.arange(n)*.5
    clocks = dict(regular=base+rng.uniform(-.05,.05,n),
                  renewal=base+np.cumsum(rng.uniform(-.10,.10,n)),
                  wander=base+np.cumsum(rng.uniform(-.16,.16,n)))
    jitter = rng.normal(0.,.085,n)
    noise = rng.normal(0.,3.,(n,3))
    speed_error = rng.normal(0.,.45,(n,3))
    transit = rng.lognormal(np.log(.003),.35,n)
    inbox = rng.lognormal(np.log(.009),.45,n)
    tokens = rng.choice(2**30,size=n,replace=False)
    loss = rng.random(n)
    common = rng.uniform(-.055,.055)
    for case in CASES:
        pulses = clocks['renewal' if case.startswith('renewal') else
                        'wander' if case.startswith('wander') else 'regular']
        offset = .5 if case=='alias' else delay
        queued = case.endswith(('queue','clear')) or case=='alias'
        def age(t):
            return offset*float(t<switch if case.endswith('clear') else t>=switch)
        spatial,timing = noise.copy(),jitter.copy()
        for i in range(1,n):
            dt = pulses[i]-pulses[i-1]
            a,b = .15**dt,.9**(dt/.2)
            timing[i] = a*timing[i-1]+np.sqrt(1.-a*a)*timing[i]
            spatial[i] = b*spatial[i-1]+np.sqrt(1.-b*b)*spatial[i]
        actual = pulses-common-timing
        if case=='state_age':
            actual -= delay*(pulses>=switch)
        motion = (pos(actual+.05)-pos(actual-.05))/.1
        data = dict(pulse=pulses,axis=normalize(motion),point=pos(actual)+spatial,
                    velocity=motion+speed_error)
        events,truth = [],{}
        for j,t in enumerate(pulses):
            if loss[j]<(.40 if case.startswith('missed') else .15):
                continue
            capture = t+transit[j]+(age(t) if queued else 0.)
            obs = Observation(float(capture-.003),token=int(tokens[j]))
            events.append((float(capture+inbox[j]),0,j,obs))
        for i in scene[6][1]:
            if scene[11][i]<.15:
                continue
            t = scene[7][i]
            cutoff = t-age(t)
            j = int(np.searchsorted(pulses,cutoff,side='right')-1)
            if not 0<=j<n:
                raise ValueError('missing pulse support')
            stated = float(t-round(float(cutoff-pulses[j]),1))
            arrival = float(t+min(4.,.35*np.exp(.6*scene[9][i])+.8*(scene[10][i]<.10)))
            obs = Observation(stated,token=int(tokens[j]))
            events.append((arrival,1,int(i),obs))
            if scene[12][i]<.12:
                events.append((arrival+.85,1,int(i),obs))
            truth[int(i)] = j
        yield case,onset,data,sorted(events,key=lambda r:r[:2]),truth


def audit(agent):
    split = agent.initial['before']
    return [agent.history[j].t for j in (split-1,split)]


def trial(scene,name,seed):
    for case,onset,source,events,truth in schedule(scene,name,seed):
        selected,_,_,_ = dispatch(scene,events,'key_carry')
        arms = sample(scene,source,selected,truth,onset,25,case,seed,name,audit=audit)
        compact = {}
        for key,event in arms.items():
            if event is None:
                compact[key] = None
                continue
            first = event['first']
            now = first['decision']
            left,right = event['audit']
            # Relative timing only. Discard tokens, source indices, absolute
            # clocks and future receipts before any timing policy is called.
            observed = sorted(round(obs.epoch-right,6) for a,k,_,obs in events
                              if k==0 and a<=now and left-4.5<=obs.epoch<=now)
            compact[key] = dict(early=event['early'],verified=event['verified'],
                                value=first['estimate'],speed=first['speed'],sd=first['sd'],
                                gap=right-left,receipts=observed)
        yield dict(seed=seed,name=name,case=case,arms=compact)


def manifest():
    return {m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in PINNED}


def run(folder,cache,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        plan = folder/'design.json'
        if plan.exists() and json.loads(plan.read_text())!=manifest():
            raise ValueError('definition changed')
        if not plan.exists():
            save(plan,manifest())
        fleet = Fleet()
        for role,(first,count) in SPLITS.items():
            for seed in range(first,first+count):
                path = folder/f'{seed}.gz'
                if path.exists():
                    continue
                rows = []
                for name in clips(role):
                    if (time.time()>=deadline or (folder/'STOP').exists() or
                            (folder.parent/'STOP').exists() or shutil.disk_usage(folder).free<12*1024**3):
                        return
                    rows.extend(trial(draw(name,seed,cache,fleet),name,seed))
                tmp = path.with_suffix('.part')
                tmp.write_bytes(gzip.compress(json.dumps(rows,allow_nan=False).encode(),mtime=0))
                tmp.replace(path)
                print(role,seed,flush=True)


def read(folder,role):
    if json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('definition changed')
    first,count = SPLITS[role]
    for seed in range(first,first+count):
        expected = {(name,c) for name in clips(role) for c in CASES}
        rows = json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes()))
        for r in rows:
            expected.remove((r['name'],r['case']))
            if r['seed']!=seed or set(r['arms'])!={'0','1','-1'}:
                raise ValueError('invalid tape')
            yield r
        if expected:
            raise ValueError('missing paired profile')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(a.folder,a.cache,a.until.timestamp())
