"""Prospective receiver-cadence screens on unchanged 1 Hz optical decisions."""
import argparse
from dataclasses import replace
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,draw,score,timeline,signature
from .joint_fault_trials import release
from .latency_run import exclusive,save
from .pulse_trials import schedule,OFFSETS as PULSE_OFFSETS
from .ray_path import PathMonitor
from .receipt_switch import delivered,FIELDS as TIMING
from .revision_trials import clips
from .scan_transfer_results import frozen
from .split_scan import candidates,FIELDS
from .split_scan_model import scores,LEVELS
from .split_scan_trials import SIZES,OFFSETS,SIGNS,plan as source

SETS = dict(dev=('train',810000,24),test=('test',811008,120))
CASES = ('normal','drift','queue','queue_drift','clear','renewal','renewal_queue',
         'wander','wander_queue','missed','missed_queue','state_age','alias')
COLUMNS = ('early','verified','delay','reference','both','blend',*TIMING)
LIMIT = 96*1024**2


def design(split,seed):
    _,start,n = SETS[split]
    i = seed-start
    if not 0<=i<n:
        raise ValueError('invalid trial')
    return SIZES[i%4],OFFSETS[(i//4)%3]


def conditions(scene,name,seed):
    rng = np.random.default_rng(int(signature(['receipt_switch',name,seed])[:16],16))
    ramp = scene[2][0]['t']+rng.uniform(3.,11.)
    amount = rng.uniform(.75,3.25)*rng.choice((-1.,1.))
    for case,onset,data,events,truth in schedule(scene,name,seed):
        if case not in CASES:
            continue
        switch = onset-PULSE_OFFSETS[(seed//3)%3]
        selected = release(scene,events)
        receipts = [(a,o.epoch) for a,k,_,o in events if k==0]
        yield case,switch,data,selected,truth,receipts
        if case in ('normal','queue'):
            delta = amount*np.clip((data['pulse']-ramp)/2.,0.,1.)
            revised = dict(data,velocity=data['velocity']+delta[:,None]*data['axis'])
            yield ('drift' if case=='normal' else 'queue_drift'),switch,revised,selected,truth,receipts


def estimates(row,agent,spec):
    ref = row['path_checks'].get('path_level',0.)
    prefix = candidates(agent.buffer,agent.rays)
    if not prefix:
        return ref,0.,0.
    x = np.array([[r[k] for k in FIELDS] for r in prefix],dtype='<f4')
    bank = scores(x,spec['weights'])
    def take(m):
        match = np.flatnonzero(bank[m]>spec['cut'][m][LEVELS.index(.02)])
        return float(x[match[0],FIELDS.index('distance')]) if len(match) else 0.
    return ref,take('both'),take('blend')


def sample(scene,data,selected,truth,receipts,onset,amount,spec):
    output = {}
    pulse = data['pulse']
    for i,(t,arrival) in selected.items():
        j = truth[i]
        p,v = data['point'][j],data['velocity'][j]
        d = data['axis'][j]*amount*(pulse[j]>=onset)
        output[i] = Fix(t,arrival,triple(p),.6,triple(v)),{s:triple(p+s*d) for s in SIGNS}
    agents = {s:PathMonitor() for s in SIGNS}
    results = {s:[] for s in SIGNS}
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    for now,i in timeline(scene,output,np.zeros(len(scene[7]),bool),1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        fix,points = output[i]
        timing = None
        for sign,agent in agents.items():
            row = agent.push(replace(fix,point=points[sign]),camera,now)
            responses = estimates(row,agent,spec)
            if not any(responses):
                continue
            if timing is None:
                timing = delivered(receipts,now)
            verified = score(scene,[dict(row,t=scene[2][0]['t']+7.,alert=True)],
                             'clean',0)['identity']=='verified'
            results[sign].append([pulse[truth[i]]<onset,verified,now-onset,*responses,
                                  *(timing[k] for k in TIMING)])
    return [np.array(results[s],dtype='<f4').reshape(-1,len(COLUMNS)) for s in SIGNS]


def plan():
    modules = ('receipt_switch_trials','receipt_switch','scan_transfer_results',
               'split_scan_model','speed_gate','split_scan_stream')
    return dict(source(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in modules})


def decode(path,seed,role):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('inconsistent checkpoint')
    n = len(clips(role))*len(CASES)*3
    lengths = np.frombuffer(blob,dtype='<u2',offset=40,count=n)
    a = np.frombuffer(blob,dtype='<f4',offset=40+2*n).reshape(-1,len(COLUMNS))
    if len(a)!=lengths.sum() or not np.isfinite(a).all():
        raise ValueError('bad event layout')
    return a,lengths


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('changed study')
        if not manifest.exists():
            save(manifest,plan())
        spec = frozen()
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
                    decode(path,seed,role)
                    continue
                size,offset = design(split,seed)
                batch = []
                for name in clips(role):
                    scene = draw(name,seed,cache,fleet)
                    for expected,fields in zip(CASES,conditions(scene,name,seed),strict=True):
                        if stop():
                            return
                        case,switch,data,selected,truth,receipts = fields
                        if case!=expected:
                            raise ValueError('unexpected case order')
                        batch.extend(sample(scene,data,selected,truth,receipts,switch+offset,size,spec))
                raw = np.array([len(a) for a in batch],dtype='<u2').tobytes()+np.concatenate(batch).tobytes()
                blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                     compresslevel=3,mtime=0)
                if stop() or total+len(blob)>LIMIT:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                decode(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(split,seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
