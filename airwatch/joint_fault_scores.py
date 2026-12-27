"""Cache compact clock profile curves without frame or position histories."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import shutil
import time

from .age_bridge import observe
from .joint_fault_fit import profile
from .joint_fault_trials import SETS,plan,read
from .latency_run import exclusive,save
from .velocity_fit import fit


def reduce_event(event):
    if not event:
        return None
    first,audit = event['first'],event['audit']
    results = []
    for update in event['updates'][::2]:
        scores,linked = profile(first,update,audit)
        estimates,diagnostics = fit(first,update,audit)
        evidence = observe(first,update,audit)
        # Preserve the zero-offset reference and the whole ±800 ms curve.
        results.append(dict(curves={k:v.round(6).tolist() for k,v in scores.items()},
                            linked=linked,estimates=estimates,speed=first['speed'],
                            sigma=update['sigma_m'],n=update['n'],**diagnostics,
                            signal=evidence['signal'],disagreement=evidence['disagreement']))
    return dict(results=results,early=event['early'],verified=event['verified'],delay=event['delay'])


def manifest():
    return dict(plan(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('joint_fault_fit','joint_fault_scores',
        'age_bridge','age_profile','age_exposures','age_sparse','velocity_fit')})


def run(folder,out,split,deadline):
    out.mkdir(exist_ok=True,parents=True)
    with exclusive(out):
        design = out/'design.json'
        if design.exists() and json.loads(design.read_text())!=manifest():
            raise ValueError('changed score definition')
        if not design.exists():
            save(design,manifest())
        size = sum(p.stat().st_size for p in out.glob('*.gz'))
        for seed,source in groupby(read(folder,split),key=lambda r:r['seed']):
            path = out/f'{seed}.gz'
            if path.exists():
                continue
            batch = []
            for row in source:
                if (time.time()>=deadline or (out/'STOP').exists() or (folder/'STOP').exists()
                        or (out.parent/'STOP').exists() or shutil.disk_usage(out).free<12*1024**3):
                    return
                arms = {k:reduce_event(e) for k,e in row['arms'].items()}
                batch.append(dict(row,arms=arms))
            data = gzip.compress(json.dumps(batch,allow_nan=False).encode(),compresslevel=3,mtime=0)
            if time.time()>=deadline or size+len(data)>256*1024**2:
                return
            tmp = path.with_suffix('.part')
            tmp.write_bytes(data)
            tmp.replace(path)
            size += len(data)
            print(seed,size,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--split',choices=SETS,required=True)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(a.folder,a.out,a.split,a.until.timestamp())
