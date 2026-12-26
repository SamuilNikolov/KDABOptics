"""Capture local, time-ordered inputs for fixed-boundary speed-bias ablations."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness_trials import draw,signature
from .position_bridge import dispatch
from .position_trials import schedules
from .revision_trials import clips,magnitude,sample
from .track_revision import TrackRevision

SPLITS = dict(train=(787005,27),test=(788004,54),fixed=(789003,54))
CASES = ('step','velocity','drift','noise','late','shared','burst','recovery')


class Capture(TrackRevision):
    def record(self,now,estimate,sd):
        if not self.results:
            self.views = [v if link==self.link else None
                          for (_,link,_),v in zip(self.buffer,self.rays,strict=True)]
        else:
            self.views.append(self.rays[-1])
        return super().record(now,estimate,sd)


def history(agent):
    # A failed refit can leave an unaccepted trailing fix in history.
    n = agent.results[-1]['n']
    if len(agent.views)!=n:
        raise ValueError('mismatched observation histories')
    eye = agent.link[0][2]
    return dict(eye=eye,views=agent.views,fixes=[(f.t,f.point,f.speed) for f in agent.history[:n]])


def trial(scene,name,seed,role):
    size = magnitude(role,name,seed)
    rng = np.random.default_rng(int(signature(['speed_drift',name,seed])[:16],16))
    jump = rng.uniform(1.,3.)*rng.choice([-1.,1.])
    offset = rng.uniform(4.,10.)
    for case,start,source,events,truth in schedules(scene,name,seed,['step','shared','burst','recovery']):
        selected,_,_,_ = dispatch(scene,events,'key_carry')
        for profile in CASES[:5] if case=='step' else [case]:
            data = source
            if profile=='drift':
                # Only the reported velocity changes. Position matching uses
                # opaque position tokens throughout this experiment.
                seconds = source['pulse']-scene[2][0]['t']-offset
                gain = jump*np.clip(seconds/2.,0.,1.)
                data = dict(source,velocity=source['velocity']+gain[:,None]*source['axis'])
            arms = sample(scene,data,selected,truth,start,size,profile,seed,name,
                          factory=Capture,audit=history)
            yield dict(seed=seed,name=name,case=profile,role=role,size=size,arms=arms)


def run(cache,folder,role):
    directory = folder/role
    directory.mkdir(parents=True,exist_ok=True)
    fleet = Fleet()
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        path = directory/f'{seed}.gz'
        if path.exists():
            continue
        tmp = path.with_suffix('.part')
        with gzip.open(tmp,'wt',encoding='utf8',compresslevel=2) as f:
            for name in clips(role):
                for row in trial(draw(name,seed,cache,fleet),name,seed,role):
                    f.write(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n')
        tmp.rename(path)
        print(role,seed,flush=True)


def read(folder,role):
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        expected = {(name,c) for name in clips(role) for c in CASES}
        with gzip.open(folder/role/f'{seed}.gz','rt',encoding='utf8') as f:
            for row in map(json.loads,f):
                expected.remove((row['name'],row['case']))
                if (row['role']!=role or row['seed']!=seed or set(row['arms'])!={'0','1','-1'}
                        or row['size']!=magnitude(role,row['name'],seed)):
                    raise ValueError('unpaired size or trial')
                yield row
        if expected:
            raise ValueError('incomplete timing seed')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--roles',nargs='+',choices=SPLITS,default=list(SPLITS))
    args = parser.parse_args()
    for role in args.roles:
        run(args.cache,args.folder,role)
