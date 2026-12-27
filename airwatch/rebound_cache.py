"""Cache causal timing hypothesis fits separately from evaluation labels."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from .latency_run import exclusive,save
from .rebound import FEATURES,POLICIES,prefixes
from .rebound_trials import CASES,SETS,SIGNS,META,decode,plan
from .revision_trials import clips

WIDTH = len(META)+len(FEATURES)*len(POLICIES)
LIMIT = 144*1024**2


def schema():
    return dict(plan(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('rebound','rebound_cache')})


def compress(arms):
    parts = []
    for a in arms:
        # Preserve the original path decision even when the optical suffix
        # needed for the new estimator isn't available at that instant.
        keep = a[:,META.index('reference')]>0.
        x = np.zeros((len(a),WIDTH),dtype='<f4')
        x[:,:len(META)] = a[:,:len(META)]
        for i,values in prefixes(a[:,len(META):]):
            keep[i] = True
            x[i,len(META):] = values.ravel()
        parts.append(x[keep])
    lengths = np.array(list(map(len,parts)),dtype='<u2')
    data = np.concatenate(parts)
    if lengths.sum()!=len(data) or not np.isfinite(data).all():
        raise ValueError('invalid fit')
    return lengths.tobytes()+data.tobytes()


def unpack(path,seed,role):
    contents = gzip.decompress(path.read_bytes())
    raw = contents[40:]
    if contents[:8]!=seed.to_bytes(8,'little') or sha256(raw).digest()!=contents[8:40]:
        raise ValueError('damaged cache')
    n = len(clips(role))*len(CASES)*len(SIGNS)
    lengths = np.frombuffer(raw,dtype='<u2',count=n)
    a = np.frombuffer(raw,dtype='<f4',offset=n*2).reshape(-1,WIDTH)
    if lengths.sum()!=len(a) or not np.isfinite(a).all():
        raise ValueError('invalid candidate rows')
    return lengths,a


def run(folder,deadline):
    target = folder/'Fits'
    if json.loads((folder/'design.json').read_text())!=plan():
        raise ValueError('different trial design')
    target.mkdir(exist_ok=True)
    with exclusive(target):
        manifest = target/'schema.json'
        if not manifest.exists():
            save(manifest,schema())
        if json.loads(manifest.read_text())!=schema():
            raise ValueError('changed fit')
        total = sum(p.stat().st_size for p in target.glob('*.gz'))
        def stop():
            return time.time()>=deadline or any((p/'STOP').exists()
                                               for p in (target,folder,folder.parent))
        for role,start,n in SETS.values():
            for seed in range(start,start+n):
                if stop() or shutil.disk_usage(target).free<12*1024**3:
                    return
                path = target/f'{seed}.gz'
                if path.exists():
                    unpack(path,seed,role)
                    continue
                source = folder/path.name
                if not source.exists():
                    return
                raw = compress(decode(source,seed,role))
                blob = gzip.compress(seed.to_bytes(8,'little')+sha256(raw).digest()+raw,
                                     compresslevel=2,mtime=0)
                if stop() or total+len(blob)>LIMIT:
                    return
                tmp = path.with_suffix('.part')
                tmp.write_bytes(blob)
                unpack(tmp,seed,role)
                tmp.replace(path)
                total += len(blob)
                print(role,seed,total,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('use a deadline within ten hours')
    run(a.folder,a.until.timestamp())
