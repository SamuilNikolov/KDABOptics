"""Can independent static bearings remove apparent offsets from yaw errors?"""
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
from . import optical_fault_trials as faults
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

CASES = ('baseline','yaw','mean','median','delayed','sparse','survey','quiet','older')
FIRST,N = 831000,120
SETS = dict(test=('test',FIRST,N))


def design(split,seed,name):
    if split!='test' or not FIRST<=seed<FIRST+N or name not in clips('test'):
        raise ValueError('outside transfer split')
    rng = np.random.default_rng(int(signature(['landmark',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def estimate(expected,measured,robust=True):
    """Estimate small yaw in degrees from matched bearings only."""
    if (expected.ndim!=1 or measured.ndim!=2 or measured.shape[1]!=len(expected)
            or not np.isfinite(expected).all() or np.isinf(measured).any()):
        raise ValueError('invalid bearing matrix')
    error = (measured-expected+180.)%360.-180.
    available = np.isfinite(error).sum(1)>=3
    out = np.full(len(error),np.nan)
    reduce = np.nanmedian if robust else np.nanmean
    out[available] = reduce(error[available],axis=1)
    return out


def apply(times,stamps,values,delay,hold=.60):
    """Use only surveys already delivered by the time of each exposure."""
    if (len(stamps)!=len(values) or np.any(np.diff(stamps)<=0.) or delay<0. or hold<0.
            or not np.isfinite(stamps).all() or not np.isfinite(times).all()
            or not np.isfinite([delay,hold]).all() or np.isinf(values).any()):
        raise ValueError('invalid survey clock')
    valid = np.isfinite(values)
    delivered = stamps[valid]+delay
    i = np.searchsorted(delivered,times,side='right')-1
    out = np.zeros(len(times))
    if len(delivered):
        use = (i>=0)&(times-delivered[i]<=hold)
        out[use] = values[valid][i[use]]
    return out


def profiles(times,start,name,seed,sign):
    rng = np.random.default_rng(int(signature(['marks',seed,name])[:16],16))
    expected = np.linspace(-15.,15.,8)
    stamps = times[::3]
    actual = sign*.25*(times>=start)
    survey = rng.normal(0.,.01,len(expected))
    noise = rng.normal(0.,.02,(len(stamps),len(expected)))
    bad = np.argsort(rng.random(noise.shape),axis=1)[:,:2]
    noise[np.arange(len(stamps))[:,None],bad] += .65*sign
    zero = expected+survey+noise
    measured = zero+actual[::3,None]
    sparse = np.where(rng.random(noise.shape)<.70,np.nan,measured)
    def correct(a,delay=.03,robust=True):
        return apply(times,stamps,estimate(expected,a,robust),delay)
    robust = correct(measured)
    return dict(baseline=actual*0.,yaw=actual,mean=actual-correct(measured,robust=False),
                median=actual-robust,delayed=actual-correct(measured,.50),
                sparse=actual-correct(sparse),survey=actual-correct(measured+sign*.12),
                quiet=-correct(zero),older=actual-robust)


def rotated(scene,degrees):
    if len(degrees)!=len(scene[2]) or not np.isfinite(degrees).all():
        raise ValueError('one angle per exposure')
    c,s = np.cos(np.deg2rad(degrees)),np.sin(np.deg2rad(degrees))
    frames = []
    for i,f in enumerate(scene[2]):
        obs = []
        for item in f['observations']:
            x,y,z = item['ray_enu']
            obs.append(dict(item,ray_enu=[c[i]*x-s[i]*y,s[i]*x+c[i]*y,z]))
        frames.append(dict(f,observations=obs))
    by_time = {f['t']:f for f in frames}
    delivered = [(arrival,by_time[f['t']]) for arrival,f in scene[5]]
    return (*scene[:2],frames,*scene[3:5],delivered,*scene[6:])


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('different layout')
    return dict(faults.plan(),marks=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),scenes=list(CASES))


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
                size,offset,sign = design('test',seed,name)
                _,switch,src,keep,lookup,args = next(a for a in conditions(scene,name,seed)
                                                     if a[0]=='onset')
                angles = profiles(np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
                older = faults.older(scene[0],src,args[1],switch)
                for label in CASES:
                    if stop():
                        return
                    camera = rotated(scene,angles[label])
                    data = older if label=='older' else src
                    batch.extend(anchor.sample(camera,data,keep,lookup,switch+offset,size,'ordinary'))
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
        raise ValueError('different optical challenge')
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
