"""Paired, deadline-limited 1 Hz replay. Preserve summaries, never raw images."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time

import numpy as np

from . import forward_run as base

CASES = base.CASES + ('clear','severe','mixed')
TRAIN = tuple(sorted(base.clips('train')))
FIT_END, CAL_END, BLIND_START = 72,180,1080
FIELDS = (*base.FIELDS[:11], 'camera_mps', *base.FIELDS[12:],
          'gap','age_change','age_before','age_after','opt_before','opt_after',
          'lever','coverage','speed_change','cadence_noise')


def role(index):
    if index < 0:
        raise ValueError('negative batch')
    return ('fit' if index<FIT_END else 'calibrate' if index<CAL_END
            else 'explore' if index<BLIND_START else 'blind')


def views(index):
    return TRAIN if index<CAL_END else base.VIEWS


def schedule(index):
    seed,size = base.schedule(index)
    return seed+4500000,size


def variants(scene,name,seed):
    _,bias,change,age = base.parameters(seed,name)
    for case,start,source,selected,truth in base.variants(scene,name,seed):
        yield case,start,source,selected,truth
        if case!='step':
            continue
        after = (source['pulse']-scene[2][0]['t']>=change)[:,None]
        velocity = source['velocity']
        for label,lag in [('clear',age*(~after)),('severe',(.65+age)*after),
                          ('mixed',age*(~after))]:
            data = dict(source,point=source['point']-lag*velocity)
            if label=='mixed':
                data['velocity'] = velocity+bias*after*source['axis']
            yield label,start,data,selected,truth


def history(agent):
    audit = base.history(agent)
    audit['arrival'] = [f.arrival for f in agent.history[:len(audit['fixes'])]]
    return audit


def features(audit,k,n):
    """Summary at this decision, with no access to trailing observations."""
    if not 3<=k<=n-3 or any(len(audit[key])<n for key in ('fixes','views','arrival')):
        raise ValueError('bad prefix')
    t,p,v = map(np.asarray,zip(*audit['fixes'][:n],strict=True))
    speed = np.linalg.norm(v,axis=1)
    gap = np.diff(t)
    if np.min(gap)<=0 or np.min(speed)<8:
        raise ValueError('bad motion')
    cadence = np.median(gap[:k-1])
    age = np.asarray(audit['arrival'][:n])-t
    a,b = np.median(age[:k]),np.median(age[k:])
    before,after,levers = [],[],[]
    for i,view in enumerate(audit['views'][:n]):
        if view is None or view[2]<.1:
            continue
        exposure,normal,lever = view
        delta = p[i]-audit['eye']+(exposure-t[i])*v[i]
        (before if i<k else after).append(delta@normal/(lever*speed[i]))
        levers.append(lever)
    return (gap[k-1]-cadence,b-a,a,b,np.median(before or [0.]),np.median(after or [0.]),
            min(levers,default=0.),min(len(before)/k,len(after)/(n-k)),
            np.median(speed[k:])-np.median(speed[:k]),np.median(np.abs(gap-cadence)))


def outcome(event):
    row = np.zeros((2,len(FIELDS)),dtype='<f4')
    if event:
        row[:,:len(base.FIELDS)] = base.outcome(event)
        for i,update in enumerate(event['updates'][::2]):
            row[i,len(base.FIELDS):] = features(event['audit'],event['first']['before'],update['n'])
    return row


def stopped(folder):
    return any((path/'STOP').exists() for path in (folder,folder.parent))


def batch(folder,cache,fleet,index,deadline):
    seed,size = schedule(index)
    result = np.zeros((len(views(index)),len(CASES),3,2,len(FIELDS)),dtype='<f4')
    for i,name in enumerate(views(index)):
        scene = base.draw(name,seed,cache,fleet)
        expected = set(CASES)
        for case,start,data,selected,truth in variants(scene,name,seed):
            if time.time()>=deadline or stopped(folder):
                return None
            expected.remove(case)
            arms = base.sample(scene,data,selected,truth,start,size,
                               'noise' if case=='jitter' else case,seed,name,
                               factory=base.Capture,audit=history)
            result[i,CASES.index(case)] = [outcome(arms[k]) for k in ('0','1','-1')]
        if expected:
            raise ValueError('incomplete cases')
    return result


def manifest(deadline):
    spec = base.manifest(deadline)
    spec.pop('shape')
    spec.update(train=list(TRAIN),cases=list(CASES),fields=list(FIELDS),
                splits=[FIT_END,CAL_END,BLIND_START])
    spec['source']['coherence_run'] = sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest()
    return spec


def load_one(path,index):
    with np.load(path,allow_pickle=False) as f:
        x = f['rows']
        if (f['index'].item()!=index or x.dtype!='<f4' or not np.isfinite(x).all()
                or x.shape!=(len(views(index)),len(CASES),3,2,len(FIELDS))):
            raise ValueError('bad batch')
        return x


def verify(folder):
    design = json.loads((folder/'design.json').read_text())
    if design!=manifest(design['deadline']):
        raise ValueError('design changed')
    return design


def run(cache,folder,deadline,limit=None):
    folder.mkdir(parents=True,exist_ok=True)
    with base.exclusive(folder):
        if not 0<deadline-time.time()<=10800:
            raise ValueError('choose a future deadline within three hours')
        design = folder/'design.json'
        if not design.exists():
            base.save(design,manifest(deadline))
        if verify(folder)['deadline']!=deadline:
            raise ValueError('different deadline')
        files = sorted(folder.glob('??????.npz'))
        size = sum(f.stat().st_size for f in files)
        for i,path in enumerate(files):
            if path.name!=f'{i:06d}.npz':
                raise ValueError('missing batch')
            load_one(path,i)
        index = first = len(files)
        fleet = base.Fleet()
        def status(state):
            base.save(folder/'progress.json',dict(updated=base.now(),state=state,pid=os.getpid(),
                      first=first,batches=index,bytes=size,deadline=deadline))
        status('active')
        state = 'deadline'
        try:
            while time.time()<deadline:
                if stopped(folder):
                    break
                if limit is not None and index-first>=limit:
                    state = 'limit'
                    break
                if size>=480*1024**2 or shutil.disk_usage(folder).free<12*1024**3:
                    state = 'disk_limit'
                    break
                x = batch(folder,cache,fleet,index,deadline)
                if x is None or time.time()>=deadline or stopped(folder):
                    break
                tmp = folder/f'{index:06d}.part'
                with tmp.open('wb') as f:
                    np.savez_compressed(f,index=index,rows=x)
                load_one(tmp,index)
                size += tmp.stat().st_size
                tmp.replace(tmp.with_suffix('.npz'))
                index += 1
                status('active')
        except BaseException:
            status('failed')
            raise
        status('requested_stop' if stopped(folder) else state)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',required=True,type=datetime.fromisoformat)
    parser.add_argument('--limit',type=int)
    args = parser.parse_args()
    if args.until.tzinfo is None:
        parser.error('timezone required')
    run(args.cache,args.folder,args.until.timestamp(),args.limit)
