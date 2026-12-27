"""Fresh 1 Hz camera trials with nominally shared timestamp queues."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet
from .freshness_trials import draw
from .latency_run import exclusive,save
from .receipt_switch_trials import conditions,SIZES,OFFSETS
from .revision_trials import clips,sample
from .state_stamp_trials import compact,FIELDS
from .station_repair import Repair,calibration,MODEL
from .station_trials import CONTEXTS,clock,background,observe,plan as source

FIRST,N = 815004,120
CASES = ('normal','queue','queue_drift','renewal_queue','alias','missed_queue',
         'target_only','others_only','blackout','partial','stagger','state_age')
METHODS = ('raw','repair12','raw_gap12','supported12','shrink12','repair4','repair32')
SHAPE = (len(clips('test')),len(CASES),len(METHODS),3,len(FIELDS))


def design(seed):
    if not FIRST<=seed<FIRST+N:
        raise ValueError('invalid seed')
    return SIZES[(seed-FIRST)%4],OFFSETS[((seed-FIRST)//4)%3]


def correct(data,selected,truth,receipts,events,cut,mode):
    estimator = Repair(cut,mode)
    points = data['point'].copy()
    seen = set()
    for i,(epoch,arrival) in selected.items():
        j = truth[i]
        if j in seen:
            raise ValueError('duplicate payload')
        seen.add(j)
        lag = estimator.update(epoch,arrival,events,receipts)
        points[j] += lag*data['velocity'][j]
    return dict(data,point=points)


def trial(scene,name,seed,stop,cuts):
    size,offset = design(seed)
    out = np.zeros(SHAPE[1:],dtype='<f4')
    draws = {key:fields for key,*fields in conditions(scene,name,seed)}
    peers = background(name,seed)
    start = scene[2][0]['t']
    change,delay = clock(name,seed)
    for c,case in enumerate(CASES):
        target,context = CONTEXTS[case]
        switch,data,selected,truth,receipts = draws[target]
        if abs(change+start-switch)>1e-6:
            raise ValueError('inconsistent schedule')
        events = {n:observe(peers,n,context,change,delay)+start for n in cuts}
        for m,method in enumerate(METHODS):
            if stop():
                return None
            corrected = data
            if method!='raw':
                mode = method.rstrip('0123456789')
                count = int(method[len(mode):])
                corrected = correct(data,selected,truth,receipts,events[count],cuts[count],mode)
            result = sample(scene,corrected,selected,truth,switch+offset,size,case,seed,name)
            out[c,m] = [compact(result[k]) for k in ('0','1','-1')]
    return out


def plan():
    return dict(source(),thresholds=sha256(MODEL.read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
                **{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
                    b'\r\n',b'\n')).hexdigest() for m in ('station_repair','station_repair_trials')})


def decode(path,seed):
    blob = gzip.decompress(path.read_bytes())
    if blob[:8]!=seed.to_bytes(8,'little') or sha256(blob[40:]).digest()!=blob[8:40]:
        raise ValueError('corrupt checkpoint')
    a = np.frombuffer(blob[40:],dtype='<f4').reshape(SHAPE)
    if not np.isfinite(a).all():
        raise ValueError('invalid trial')
    return a


def run(cache,folder,deadline):
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        manifest = folder/'design.json'
        if manifest.exists() and json.loads(manifest.read_text())!=plan():
            raise ValueError('different study')
        if not manifest.exists():
            save(manifest,plan())
        fleet,cuts = Fleet(),calibration()
        total = sum(p.stat().st_size for p in folder.glob('*.gz'))
        def stop():
            return time.time()>=deadline or (folder/'STOP').exists() or (folder.parent/'STOP').exists()
        for seed in range(FIRST,FIRST+N):
            if stop() or shutil.disk_usage(folder).free<12*1024**3:
                return
            path = folder/f'{seed}.gz'
            if path.exists():
                decode(path,seed)
                continue
            batch = []
            for name in clips('test'):
                a = trial(draw(name,seed,cache,fleet),name,seed,stop,cuts)
                if a is None:
                    return
                batch.append(a)
            raw = np.stack(batch).tobytes()
            blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                 compresslevel=3,mtime=0)
            if stop() or total+len(blob)>64*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(blob)
            decode(tmp,seed)
            tmp.replace(path)
            total += len(blob)
            print(seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('deadline must be within ten hours')
    run(a.cache,a.folder,a.until.timestamp())
