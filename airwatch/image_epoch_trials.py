"""Local 1 Hz report and delivered image tapes for sample-time sensitivity."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from . import bridge_size_trials as base
from . import shape_trials
from .freshness import Fix,triple
from .freshness_trials import timeline

SETS = dict(fit=('train',880000,40),cal=('train',881000,64),test=('test',882000,120))
CASES = base.CASES
BINS = base.base.SIZES
# First eight fields are observable. Later columns are simulation-only.
FIELDS = ('release','api','x','y','z','vx','vy','vz','pulse','sample','z_noise','phase',
          'bias','step','loss','truth','dx','dy','dz')
SLOTS = 3
CAMERA = 2+SLOTS*5


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in base.clips(role):
        raise ValueError('outside sample-time study')
    rng = np.random.default_rng(int(base.signature(['image-epoch',seed,name])[:16],16))
    distance = rng.uniform(*BINS[(seed-start)%4])
    return distance,rng.choice([-1.,1.]),rng.uniform(.1,4.8)


def frames(scene):
    """Freeze exposures and actual arrival times independently of report delivery."""
    t0 = scene[2][0]['t']
    x = np.zeros((len(scene[2]),CAMERA))
    ids = {}
    for i,((arrival,f),labels) in enumerate(zip(scene[5],scene[3],strict=True)):
        x[i,:2] = f['t']-t0,arrival-t0
        if len(labels)>SLOTS:
            raise ValueError('more than three objects')
        for j,(o,label) in enumerate(zip(f['observations'],labels,strict=True)):
            if not np.allclose(o['eye_enu'],scene[1],atol=.001,rtol=0.):
                raise ValueError('camera moved')
            k = 2+5*j
            track = (f.get('epoch'),o['track'])
            x[i,k:k+5] = (*o['ray_enu'],ids.setdefault(track,len(ids)+1),label==scene[4])
    if np.any(np.diff(x[:,0])<=0.) or np.any(x[:,1]<x[:,0]):
        raise ValueError('invalid exposure schedule')
    return x


def releases(scene,src,keep,lookup):
    packets = {i:(Fix(t,at,triple(src['point'][lookup[i]]),.6,
                       triple(src['velocity'][lookup[i]])),None) for i,(t,at) in keep.items()}
    t0 = scene[2][0]['t']
    for now,i in timeline(scene,packets,np.zeros(len(scene[7]),bool),1):
        if now>t0+16.:
            break
        yield now,keep[i][0],lookup[i]


def trial(scene,split,seed,name):
    amount,sign,extra = design(split,seed,name)
    bank = {k:(s,src,args) for k,s,src,_,_,args in base.conditions(scene,name,seed)}
    switch,original,args = bank['baseline']
    pulse,normal = args[:2]
    bias = bank['drift'][1]['velocity']-bank['onset'][1]['velocity']
    rng = np.random.default_rng(int(base.signature(['bridge-shape',seed,name])[:16],16))
    shapes = base.previous.profiles(pulse-switch,rng)
    rng = np.random.default_rng(int(base.signature(['image-clock',seed,name])[:16],16))
    fraction = rng.uniform()
    boundary = switch+rng.uniform(-3.,4.)
    before = float(rng.integers(2))
    if rng.uniform()<.5:
        fraction = np.where(pulse<boundary,before,1.-before)
    z = np.clip(rng.normal(size=len(pulse)),-3.,3.)
    phase = rng.random()
    offset = rng.choice([-1.,1.])*.15
    jump = rng.choice([-1.,1.])*.3*(pulse>=switch)
    outage = switch+rng.uniform(-1.,1.)
    loss = (rng.random(len(pulse))<.25)|((pulse>=outage)&(pulse<outage+2.))
    zero = scene[2][0]['t']
    camera_tape = None
    histories = []
    for case,row in zip(CASES,base.conditions_for(scene,name,seed,sign,extra),strict=True):
        camera,onset,src,keep,lookup,shape = row
        if camera_tape is None:
            camera_tape = frames(camera)
        age = extra*dict(normal=0.,prior=1.,wandering=shapes['wandering'],
                         queue=shapes['queue'],gradual=shapes['gradual']).get(case,shapes['step'])
        actual = normal-age
        drift = bias*(2. if case=='outage' else 1.)
        velocity = base.parent.perturb(scene[0],original,normal,age*fraction,drift,False)['velocity']
        magnitude = amount*shape_trials.profile(pulse-onset,shape)
        packet = []
        for now,epoch,j in releases(scene,src,keep,lookup):
            packet.append([now-zero,epoch-zero,*(src['point'][j]-scene[1]),*velocity[j],
                           pulse[j]-zero,actual[j]-zero,z[j],phase,offset,jump[j],loss[j],
                           magnitude[j],*(magnitude[j]*src['axis'][j])])
        histories.append(np.asarray(packet,float).reshape(-1,len(FIELDS)))
    return camera_tape,histories


def manifest(split):
    return dict(base.plan(split),image_source=sha256(
        Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
        image_split=split,sizes=[list(x) for x in BINS])


def read(path,split,seed):
    count = len(base.clips(SETS[split][0]))
    with np.load(path,allow_pickle=False) as f:
        n,h,c,r = (f[k] for k in ('frames','lengths','camera','reports'))
        if (f['seed'].item()!=seed or n.shape!=(count,) or h.shape!=(count*len(CASES),)
                or n.dtype.kind!='u' or h.dtype.kind!='u' or not n.min()
                or c.shape!=(int(n.sum()),CAMERA) or r.shape!=(int(h.sum()),len(FIELDS))
                or not np.isfinite(c).all() or not np.isfinite(r).all()):
            raise ValueError('invalid image clock tape')
        return n,h,c,r


def folder(root,split):
    if split not in SETS:
        raise ValueError('unknown sample split')
    return root/('ImageEpoch'+split.capitalize())


def run(root,cache,split,deadline):
    out = folder(root,split)
    out.mkdir(parents=True,exist_ok=True)
    with base.exclusive(out):
        path = out/'plan.json'
        if not path.exists():
            base.save(path,manifest(split))
        if json.loads(path.read_text())!=manifest(split):
            raise ValueError('changed design')
        def stop():
            return time.time()>=deadline or (root/'STOP').exists() or (out/'STOP').exists()
        role,start,n = SETS[split]
        fleet = base.Fleet()
        total = sum(p.stat().st_size for p in out.glob('*.npz'))
        for seed in range(start,start+n):
            if stop() or shutil.disk_usage(out).free<12*1024**3:
                return
            target = out/f'{seed}.npz'
            if target.exists():
                read(target,split,seed)
                continue
            frames_out,inputs = [],[]
            for name in base.clips(role):
                if stop():
                    return
                c,r = trial(base.draw(name,seed,cache,fleet),split,seed,name)
                frames_out.append(c)
                inputs.extend(r)
            tmp = target.with_suffix('.part')
            with tmp.open('wb') as f:
                np.savez_compressed(f,seed=seed,frames=np.array(list(map(len,frames_out)),dtype='<u2'),
                                    lengths=np.array(list(map(len,inputs)),dtype='<u2'),
                                    camera=np.concatenate(frames_out),reports=np.concatenate(inputs))
            total += tmp.stat().st_size
            read(tmp,split,seed)
            if stop() or total>160*1024**2:
                return
            tmp.replace(target)
            print(seed,total,flush=True)


def data(root,split,start_at=0,count=None):
    out = folder(root,split)
    if json.loads((out/'plan.json').read_text())!=manifest(split):
        raise ValueError('incompatible image age study')
    _,start,n = SETS[split]
    count = n-start_at if count is None else count
    if start_at<0 or count<=0 or start_at+count>n:
        raise ValueError('invalid split range')
    blocks = [read(out/f'{i}.npz',split,i) for i in range(start+start_at,start+start_at+count)]
    return tuple(np.concatenate(v) for v in zip(*blocks,strict=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('root',type=Path)
    p.add_argument('split',choices=SETS)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.root,a.cache,a.split,a.until.timestamp())
