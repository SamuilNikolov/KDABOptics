"""Separate the value of an attached position clock and static optical references."""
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
from . import optical_fault_trials as faults
from . import yaw_age_trials as yaw
from . import yaw_buffer_trials as buffer
from .state_stamp import project
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

SETS = dict(dev=('train',836004,48),test=('test',837000,120))
CASES = ('raw','camera','clock','both','stable','sparse','ramp','jump','missing')


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['aids',seed,name])[:16],16))
    return rng.uniform(10.,65.),rng.uniform(-3.,3.),rng.choice([-1.,1.])


def advance(source,selected,lookup,stamps):
    """Project a payload only if it carries a usable measurement timestamp."""
    point = source['point'].copy()
    keep = {}
    used = set()
    for i,(epoch,arrival) in selected.items():
        j = lookup[i]
        if j in used:
            raise ValueError('duplicate position')
        used.add(j)
        stamp = stamps[j]
        if stamp is None or not np.isfinite(stamp) or not -.75<=epoch-stamp<=2.:
            continue
        point[j] = project(point[j],source['velocity'][j],epoch,stamp)
        keep[i] = epoch,arrival
    return dict(source,point=point),keep


def references(times,switch,name,seed,sign):
    step,ramp = yaw.rotations(times,switch,name,seed,sign)
    rng = np.random.default_rng(int(signature(['aids-ref',seed,name])[:16],16))
    expected = np.linspace(-15.,15.,8)
    stamps = times[::3]
    survey = rng.normal(0.,.01,len(expected))
    noise = rng.normal(0.,.02,(len(stamps),len(expected)))
    bad = np.argsort(rng.random(noise.shape),axis=1)[:,:2]
    noise[np.arange(len(stamps))[:,None],bad] += .65*rng.choice([-1.,1.])
    static = expected+survey+noise
    sparse = np.where(rng.random(noise.shape)<.70,np.nan,static)
    def correct(a):
        errors = marks.estimate(expected,static+a[::3,None])
        return a-marks.apply(times,stamps,errors,.03)
    partial = buffer.strict(stamps,expected,sparse+step[::3,None])
    return step,correct(step),correct(ramp),step-marks.apply(times,stamps,partial,.03,1.2)


def conditions_for(scene,name,seed,sign):
    bank = {c:(t,src,keep,lookup,args)
            for c,t,src,keep,lookup,args in conditions(scene,name,seed)}
    switch,src,_,lookup,args = bank['onset']
    pulse,actual,noise,_,jump,missing = args
    keep = bank['outage'][2]
    extra = faults.older(scene[0],src,actual,switch)
    drift = bank['drift'][1]
    raw = dict(extra,velocity=extra['velocity']+(drift['velocity']-src['velocity']))
    # These simulated measurements are the only new timing input to advance.
    reported = actual-.45*(pulse>=switch)+.05*noise
    aligned,released = advance(raw,keep,lookup,reported)
    step,corrected,ramp,sparse = references(
        np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    rotated = marks.rotated(scene,step)
    calibrated = marks.rotated(scene,corrected)
    for case in CASES:
        camera,data,chosen = calibrated,aligned,released
        if case in ('raw','camera'):
            data,chosen = raw,keep
        if case in ('raw','clock'):
            camera = rotated
        elif case=='stable':
            camera = scene
        elif case=='sparse':
            camera = marks.rotated(scene,sparse)
        elif case=='ramp':
            camera = marks.rotated(scene,ramp)
        elif case=='jump':
            data,chosen = advance(raw,keep,lookup,reported+jump)
        elif case=='missing':
            data,chosen = advance(raw,keep,lookup,np.where(missing,np.nan,reported))
        yield camera,switch,data,chosen,lookup,'ordinary'


def plan():
    if len(CASES)!=len(anchor.CASES):
        raise ValueError('wrong archive dimensions')
    return dict(buffer.plan(),yaw=yaw.plan(),projection=sha256(
        Path(__file__).with_name('state_stamp.py').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
        aids=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),equipment=list(CASES))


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
        for split,(role,start,n) in SETS.items():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(folder).free<12*1024**3:
                    return
                path = folder/f'{seed}.gz'
                if path.exists():
                    anchor.unpack(path,seed,role)
                    continue
                batch = []
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    size,offset,sign = design(split,seed,name)
                    for camera,switch,src,keep,lookup,shape in conditions_for(scene,name,seed,sign):
                        if stop():
                            return
                        batch.extend(anchor.sample(camera,src,keep,lookup,switch+offset,size,shape))
                blob = anchor.encode(seed,batch)
                if stop() or total+len(blob)>160*1024**2:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                anchor.unpack(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(seed,total,flush=True)


def data(folder,split):
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('changed study')
    role,start,n = SETS[split]
    parts = [anchor.unpack(folder/f'{i}.gz',i,role) for i in range(start,start+n)]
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
