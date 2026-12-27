"""Simulated 1 Hz API-only timing. No receiver matching, position tokens or sample tags."""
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
from . import aid_trials as aids
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES
from .rebound_trials import FIELDS,conditions
from .revision_trials import clips

from . import untimed_trials as parent

SETS = dict(dev=('train',858000,48),test=('test',859008,120))
CASES = ('stable','state','recover','separate','queue','disclosed','snapshot','burst','yaw')
SIZES = ((10.,25.),(25.,45.),(45.,65.),(65.,120.))


def design(split,seed,name):
    role,start,n = SETS[split]
    if not start<=seed<start+n or name not in clips(role):
        raise ValueError('outside study')
    rng = np.random.default_rng(int(signature(['api-hidden',seed,name])[:16],16))
    lo,hi = SIZES[(seed-start)%4]
    return rng.uniform(lo,hi),rng.uniform(-3.,3.),rng.choice([-1.,1.]),rng.uniform(.1,1.8)


def accept(events):
    """In arrival order, suppress repeated payloads and snapshots older than one seen."""
    latest = -np.inf
    epochs,payloads = set(),set()
    for arrival,snapshot,epoch,payload,ref in events:
        if snapshot<=latest:
            continue
        latest = snapshot
        if (arrival-epoch>3. or epoch in epochs or payload in payloads):
            continue
        epochs.add(epoch)
        payloads.add(payload)
        yield ref,epoch,arrival


def snapshots(scene,src,switch,extra,case):
    """Generate the upstream cache and the exposed, 100 ms rounded age separately."""
    pulses = src['pulse']
    events,lookup = [],{}
    for i in scene[6][1]:
        if scene[11][i]<.15:
            continue
        t = float(scene[7][i])
        if case=='burst' and switch-1.<=t<switch+1.5:
            continue
        lag = extra if t>=switch and case in ('queue','disclosed','snapshot') else 0.
        cutoff = t-lag
        j = int(np.searchsorted(pulses,cutoff,side='right')-1)
        if j<0:
            raise ValueError('insufficient source history')
        age = round(float((t if case=='disclosed' else cutoff)-pulses[j]),1)
        epoch = t if case=='snapshot' else t-age
        arrival = t+min(4.,.35*np.exp(.6*scene[9][i])+.8*(scene[10][i]<.10))
        payload = tuple(src['point'][j])+tuple(src['velocity'][j])
        events.append((arrival,t,epoch,payload,i))
        if scene[12][i]<.12:
            events.append((arrival+.85,t,epoch,payload,i))
        lookup[i] = j
    keep = {i:(epoch,at) for i,epoch,at in accept(sorted(events))}
    return keep,lookup


def conditions_for(scene,name,seed,sign,extra):
    # Reuse only sampled positions, noise, timing draws and drift. Discard the
    # auxiliary receiver's matching decisions and all capture timestamps.
    bank = {c:(s,src,args) for c,s,src,_,_,args in conditions(scene,name,seed)}
    switch,base,args = bank['baseline']
    pulse,normal = args[:2]
    bias = bank['drift'][1]['velocity']-bank['onset'][1]['velocity']
    step,corrected,_,_ = aids.references(
        np.array([f['t'] for f in scene[2]]),switch,name,seed,sign)
    calibrated = aids.marks.rotated(scene,corrected)
    raw = aids.marks.rotated(scene,step)
    for case in CASES:
        hidden = extra*(pulse>=switch) if case in ('state','separate','burst','yaw') else (
            extra*(pulse<switch) if case=='recover' else np.zeros_like(pulse))
        src = parent.perturb(scene[0],base,normal,hidden,
                             2.*bias if case=='burst' else bias,case=='separate')
        keep,lookup = snapshots(scene,src,switch,extra,case)
        yield (raw if case=='yaw' else calibrated),switch,src,keep,lookup,'ordinary'


def plan():
    return dict(parent.plan(),api_hidden=sha256(Path(__file__).read_bytes().replace(
        b'\r\n',b'\n')).hexdigest(),api_cases=list(CASES))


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
                    size,offset,sign,extra = design(split,seed,name)
                    for camera,switch,src,keep,lookup,shape in conditions_for(scene,name,seed,sign,extra):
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
