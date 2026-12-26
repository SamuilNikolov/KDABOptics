"""Bounded paired stress study of camera and speed evidence on 1 Hz snapshots."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw,signature
from .latency_run import exclusive,now,save
from .position_bridge import dispatch
from .position_trials import schedules
from .revision_trials import clips,sample
from .velocity_tapes import Capture,history
from .velocity_fit import fit,METHODS

SIZES = (10,15,20,25,40,60)
BLOCK = 3*len(SIZES)
VIEWS = tuple(sorted(clips('test')))
CASES = ('stable','step','recovery','burst','shared','dense','slow',
         'small_bias','large_bias','drift','jitter','state_age','coupled')
FIELDS = ('active','early','link','latency','speed','z','scatter','sigma','n','time',
          'velocity','optical','information','joint','consensus',*METHODS)
SHAPE = (len(VIEWS),len(CASES),3,2,len(FIELDS))
PINNED = ('forward_run','velocity_fit','velocity_tapes','revision_trials','track_revision',
          'position_trials','position_bridge','position_join','freshness','freshness_trials',
          'ray_path','ray_change','epoch_shift','epoch_bias','latency_run')


def schedule(index):
    # schedules() assigns the offset by (seed // 3) % 3.
    return 900000+9*index+3*((index//len(SIZES))%3),SIZES[index%len(SIZES)]


def parameters(seed,name):
    rng = np.random.default_rng(int(signature(['paired_velocity',name,seed])[:16],16))
    sign = rng.choice([-1.,1.])
    return sign*rng.uniform(.25,1.),sign*rng.uniform(1.,3.),rng.uniform(4.,10.),rng.uniform(.10,.65)


def variants(scene,name,seed):
    small,large,change,age = parameters(seed,name)
    for base,start,source,events,truth in schedules(scene,name,seed,CASES[:7]):
        selected,_,_,_ = dispatch(scene,events,'key_carry')
        t = source['pulse']-scene[2][0]['t']-change
        u = source['axis']
        for case in (base,*CASES[7:]) if base=='step' else (base,):
            data = dict(source)
            if case in ('small_bias','large_bias','drift','coupled'):
                amount = small if case=='small_bias' else large
                delta = amount*np.clip(.5*t,0.,1.)[:,None] if case=='drift' else amount
                data['velocity'] = source['velocity']+delta*u
            if case in ('state_age','coupled'):
                data['point'] = source['point']-age*(t[:,None]>=0.)*source['velocity']
            yield case,start,data,selected,truth


def outcome(event):
    result = np.zeros((2,len(FIELDS)),dtype='<f4')
    if event:
        first = event['first']
        for i,update in enumerate(event['updates'][::2]):
            values,info = fit(first,update,event['audit'])
            result[i] = (1,event['early'],event['verified'],event['delay'],first['speed'],
                         first['z'],first['scatter'],update['sigma_m'],update['n'],
                         update['available_s']-first['decision'],info['velocity'],info['optical'],
                         info['information'],info['joint'],info['consensus'],*(values[m] for m in METHODS))
    return result


def batch(folder,cache,fleet,index,deadline):
    seed,size = schedule(index)
    a = np.zeros(SHAPE,dtype='<f4')
    for i,name in enumerate(VIEWS):
        scene = draw(name,seed,cache,fleet)
        seen = set()
        for case,start,source,selected,truth in variants(scene,name,seed):
            if time.time()>=deadline or (folder/'STOP').exists():
                return None
            if case in seen:
                raise ValueError('duplicate profile')
            seen.add(case)
            arms = sample(scene,source,selected,truth,start,size,'noise' if case=='jitter' else case,
                          seed,name,factory=Capture,audit=history)
            a[i,CASES.index(case)] = [outcome(arms[k]) for k in ('0','1','-1')]
        if seen!=set(CASES):
            raise ValueError('missing profile')
    if not np.isfinite(a).all():
        raise ValueError('non-finite estimate')
    return a


def manifest(deadline):
    return dict(version=1,deadline=deadline,views=list(VIEWS),cases=list(CASES),sizes=list(SIZES),
                fields=list(FIELDS),shape=list(SHAPE),source={
                    name:sha256(Path(__file__).with_name(name+'.py').read_bytes().replace(
                        b'\r\n',b'\n')).hexdigest() for name in PINNED})


def load_one(path,index):
    data = gzip.decompress(path.read_bytes())
    if (len(data)!=40+4*np.prod(SHAPE) or int.from_bytes(data[:8],'little')!=index
            or sha256(data[40:]).digest()!=data[8:40]):
        raise ValueError('invalid checkpoint')
    return np.frombuffer(data[40:],'<f4').reshape(SHAPE)


def read(folder,limit):
    design = json.loads((folder/'design.json').read_text())
    if design!=manifest(design['deadline']):
        raise ValueError('different definition')
    for index in range(limit):
        yield index,load_one(folder/f'{index:06d}.gz',index)


def run(cache,folder,deadline,limit=None):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        if not 0<deadline-time.time()<=36000:
            raise ValueError('choose a future deadline within ten hours')
        design = folder/'design.json'
        if not design.exists():
            save(design,manifest(deadline))
        files = list(folder.glob('??????.gz'))
        size = sum(f.stat().st_size for f in files)
        index = sum(1 for _ in read(folder,len(files)))
        first = index
        start = time.time()
        fleet = Fleet()
        def status(state):
            save(folder/'progress.json',dict(started=start,updated=now(),state=state,pid=os.getpid(),
                 first=first,batches=index,bytes=size,deadline=deadline,elapsed_s=time.time()-start,
                 arms=index*len(CASES)*len(VIEWS)*3))
        status('active')
        final = 'deadline'
        try:
            while time.time()<deadline:
                if (folder/'STOP').exists():
                    final = 'requested_stop'
                    break
                if limit is not None and index-first>=limit:
                    final = 'limit'
                    break
                if size>=384*1024**2 or shutil.disk_usage(folder).free<12*1024**3:
                    final = 'disk_limit'
                    break
                a = batch(folder,cache,fleet,index,deadline)
                if a is None:
                    final = 'requested_stop' if (folder/'STOP').exists() else 'deadline'
                    break
                raw = a.tobytes()
                blob = index.to_bytes(8,'little')+sha256(raw).digest()+raw
                tmp = folder/f'{index:06d}.part'
                size += tmp.write_bytes(gzip.compress(blob,compresslevel=3,mtime=0))
                load_one(tmp,index)
                tmp.replace(tmp.with_suffix('.gz'))
                index += 1
                status('active')
        except BaseException:
            status('failed')
            raise
        status(final)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--limit',type=int)
    a = p.parse_args()
    if a.until.tzinfo is None:
        p.error('timezone is required')
    run(a.cache,a.folder,a.until.timestamp(),a.limit)
