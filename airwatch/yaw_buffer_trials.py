"""Compare reference retention and a bounded optical delivery delay."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from . import anchor_trials as anchor
from . import landmark_trials as marks
from . import sparse_yaw_trials as sparse
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

CASES = ('baseline','yaw','consensus','retain','strict','wait150','wait300','blackout','burst')
FIRST,N = 835008,120


def design(seed,name):
    if not FIRST<=seed<FIRST+N or name not in clips('test'):
        raise ValueError('outside transfer split')
    rng = np.random.default_rng(int(signature(['buffered-pointing',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


DELAYS = {'wait150':.15,'wait300':.30}


def strict(stamps,expected,measured):
    """Require support from four separate directions and three updates."""
    # Use the same validation rules and wrapped angle convention as the
    # six-update policy. The longer history is local to the new estimate.
    sparse.aggregate(stamps,expected,measured)
    z = (measured-expected+180.)%360.-180.
    idx = np.arange(len(stamps))[:,None]-np.arange(10)
    present = (idx>=0)&(stamps[:,None]-stamps[idx.clip(min=0)]<=.95)
    history = np.where(present[:,:,None],z[idx.clip(min=0)],np.nan)
    x = history.reshape(len(stamps),10*len(expected))
    n = np.isfinite(x).sum(1)
    mid = sparse.median(x)
    agree = abs(history-mid[:,None,None])<=.075
    k = agree.sum((1,2))
    ok = ((k>=7)&(k*5>=3*n)&(agree.any(1).sum(1)>=4)&(agree.any(2).sum(1)>=3)
          &agree[:,:2].any((1,2)))
    clean = np.where(agree.reshape(x.shape),x,np.nan)
    return np.where(ok,sparse.median(clean),np.nan)


def profiles(times,start,name,seed,sign):
    rng = np.random.default_rng(int(signature(['buffered-ref',seed,name])[:16],16))
    expected = np.linspace(-15.,15.,8)
    stamps = times[::3]
    yaw = sign*.25*(times>=start)
    survey = rng.normal(0.,.01,len(expected))
    noise = rng.normal(0.,.02,(len(stamps),len(expected)))
    order = np.argsort(rng.random(noise.shape),axis=1)
    scatter = np.where(rng.random(noise.shape)<.70,np.nan,noise)
    observed = expected+survey+yaw[::3,None]+scatter
    idx = np.arange(len(stamps))[:,None]
    observed[idx,order[:,:2]] += .65*sign
    blackout = np.where(abs(stamps[:,None]-start)<.5,np.nan,observed)
    burst = observed.copy()
    burst[idx,order[:,2:6]] += .65*sign*((stamps>=start)&(stamps<start+.8))[:,None]
    def residual(a,wait=0.,hold=1.20):
        # Deliberately releasing a delayed exposure costs camera availability
        # at its original report deadline. Do not advance the report clock.
        return yaw-marks.apply(times+wait,stamps,a,.03,hold)
    quick = sparse.aggregate(stamps,expected,observed)[1]
    steady = strict(stamps,expected,observed)
    return dict(baseline=yaw*0.,yaw=yaw,consensus=residual(quick,hold=.25),
                retain=residual(quick),strict=residual(steady),
                wait150=residual(steady,DELAYS['wait150']),
                wait300=residual(steady,DELAYS['wait300']),
                blackout=residual(strict(stamps,expected,blackout)),
                burst=residual(strict(stamps,expected,burst)))


def corrected(scene,residual,label):
    if label not in CASES:
        raise ValueError('unknown buffer policy')
    view = marks.rotated(scene,residual)
    delay = DELAYS.get(label,0.)
    deliveries = [(max(arrival,f['t']+delay),f) for arrival,f in view[5]]
    return (*view[:5],deliveries,*view[6:])


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive shape')
    return dict(sparse.plan(),buffered=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),variants=list(CASES))


def run(cache,folder,deadline):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if not manifest.exists():
            save(manifest,plan())
        if json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        fleet = Fleet()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            path = folder/f'{seed}.gz'
            if path.exists():
                anchor.unpack(path,seed,'test')
                continue
            batch = []
            for name in clips('test'):
                scene = draw(name,seed,cache,fleet)
                size,offset,sign = design(seed,name)
                _,switch,src,keep,lookup,_ = next(a for a in conditions(scene,name,seed)
                                                if a[0]=='onset')
                angles = profiles(np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
                for label in CASES:
                    if stop():
                        return
                    camera = corrected(scene,angles[label],label)
                    batch.extend(anchor.sample(camera,src,keep,lookup,switch+offset,size,'ordinary'))
            blob = anchor.encode(seed,batch)
            if stop() or total+len(blob)>96*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            anchor.unpack(tmp,seed,'test')
            tmp.replace(path)
            total += len(blob)
            print(seed,total,flush=True)


def data(folder):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different reference challenge')
    parts = [anchor.unpack(folder/f'{i}.gz',i,'test') for i in range(FIRST,FIRST+N)]
    ns,rows = (np.concatenate(items) for items in zip(*parts,strict=True))
    k = len(anchor.META)+len(FIELDS)
    x = rows[:,k:].reshape(-1,len(POLICIES),len(FEATURES))
    return rows[:,:len(anchor.META)],rows[:,len(anchor.META):k],x,ns.astype(int)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
