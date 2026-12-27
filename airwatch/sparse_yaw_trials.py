"""Causal reference consensus for synthetic camera yaw under missing matches."""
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
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

CASES = ('baseline','yaw','frame','pooled','consensus','gated','delayed','blackout','burst')
FIRST,N = 832008,120


def design(seed,name):
    if not FIRST<=seed<FIRST+N or name not in clips('test'):
        raise ValueError('outside transfer split')
    rng = np.random.default_rng(int(signature(['sparse-pointing',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def median(a):
    valid = np.isfinite(a).sum(1)
    y = np.sort(a,axis=1)
    i = np.arange(len(a))
    return .5*(y[i,(valid-1)//2]+y[i,valid//2])


def aggregate(stamps,expected,measured):
    """Return pooled and majority-consensus estimates at each update.

    Each column is one surveyed reference. Allow at most the six most
    recent updates within 550 ms. The reference matching itself is assumed.
    """
    if (stamps.ndim!=1 or expected.ndim!=1 or not len(expected)
            or measured.shape!=(len(stamps),len(expected)) or np.isinf(measured).any()
            or not np.isfinite(stamps).all() or not np.isfinite(expected).all()
            or np.any(np.diff(stamps)<=0.)):
        raise ValueError('invalid reference series')
    z = (measured-expected+180.)%360.-180.
    j = np.arange(len(stamps))[:,None]-np.arange(6)
    valid = (j>=0)&(stamps[:,None]-stamps[j.clip(min=0)]<=.55)
    history = np.where(valid[:,:,None],z[j.clip(min=0)],np.nan)
    x = history.reshape(len(stamps),6*len(expected))
    n = np.isfinite(x).sum(1)
    pool = np.where(n>=3,median(x),np.nan)
    inside = abs(history-pool[:,None,None])<=.075
    k = inside.sum((1,2))
    recent = inside[:,:2].any((1,2))
    ok = ((k>=5)&(k*5>=3*n)&recent&(inside.any(1).sum(1)>=3)
          &(inside.any(2).sum(1)>=2))
    clean = np.where(inside.reshape(x.shape),x,np.nan)
    return pool,np.where(ok,median(clean),np.nan)


def compensate(times,stamps,values,delay):
    """Expire 250 ms after delivery. Return NaN where the view is untrusted."""
    v = marks.apply(times,stamps,values,delay,.25)
    active = marks.apply(times,stamps,np.where(np.isfinite(values),1.,np.nan),delay,.25)
    return np.where(active>0.,v,np.nan)


def profiles(times,start,name,seed,sign):
    rng = np.random.default_rng(int(signature(['sparse-ref',seed,name])[:16],16))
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
    pool,common = aggregate(stamps,expected,observed)
    frame = marks.estimate(expected,observed)
    robust = compensate(times,stamps,common,.03)
    def stress(a,delay=.03):
        v = common if a is observed else aggregate(stamps,expected,a)[1]
        return yaw-compensate(times,stamps,v,delay)
    return dict(baseline=yaw*0.,yaw=yaw,frame=yaw-marks.apply(times,stamps,frame,.03),
                pooled=yaw-marks.apply(times,stamps,pool,.03),
                consensus=yaw-np.nan_to_num(robust),gated=yaw-robust,
                delayed=stress(observed,.5),blackout=stress(blackout),burst=stress(burst))


def corrected(scene,residual):
    if np.isinf(residual).any():
        raise ValueError('nonfinite angle')
    view = marks.rotated(scene,np.nan_to_num(residual))
    labels = list(view[3])
    for i in np.flatnonzero(np.isnan(residual)):
        view[2][i]['observations'] = []
        labels[i] = []
    return (*view[:3],labels,*view[4:])


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive shape')
    return dict(marks.plan(),consensus=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),panels=list(CASES))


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
                    camera = corrected(scene,angles[label])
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
