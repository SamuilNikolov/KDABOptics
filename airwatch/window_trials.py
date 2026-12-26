"""Replay the paired clock cases with distinct release windows and token checks."""
import argparse
from datetime import datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

from flight import Fleet
from .freshness_trials import draw
from .latency_run import exclusive,save
from .pulse_trials import audit
from .revision_trials import clips,sample
from .twin_clock import dispatch
from .twin_trials import START,COUNT,paired,manifest as twin_manifest
from .twin_window import HOLDS,radius,select


def rows(scene,name,seed):
    for case,onset,data,events,truth in paired(scene,name,seed):
        original,_ = dispatch(scene,events,'prefer')
        tokens = {i:o.token for _,kind,i,o in events if kind==2}
        old_repeat = len(original)-len({tokens[i] for i in original})
        cache = {}
        for mode,hold in HOLDS.items():
            selected,direct,skips,pairs = select(events,scene[7],scene[2][0]['t']+16.,hold)
            if len({tokens[i] for i in selected})!=len(selected):
                raise ValueError('duplicate emission')
            key = tuple(selected.items())
            if key not in cache:
                cache[key] = sample(scene,data,selected,truth,onset,25,case,seed,name,audit=audit)
            compact = {}
            support = {}
            for k,event in cache[key].items():
                compact[k],support[k] = None,None
                if event is not None:
                    first = event['first']
                    compact[k] = [event['early'],event['verified'],event['delay'],
                                  first['estimate'],event['updates'][-1]['estimate_m']]
                    support[k] = radius(pairs,first['decision'],*event['audit'])
            yield dict(seed=seed,name=name,case=case,mode=mode,n=len(selected),direct=direct,
                       skips=skips,old_repeat=old_repeat,arms=compact,support=support)


def manifest():
    return dict(twin_manifest(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('twin_window','window_trials')})


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        design = folder/'design.json'
        if design.exists() and json.loads(design.read_text())!=manifest():
            raise ValueError('definition changed')
        if not design.exists():
            save(design,manifest())
        fleet = Fleet()
        for seed in range(START,START+COUNT):
            path = folder/f'{seed}.gz'
            if path.exists():
                continue
            results = []
            for name in clips('test'):
                if (time.time()>=deadline or (folder/'STOP').exists() or
                        (folder.parent/'STOP').exists() or shutil.disk_usage(folder).free<12*1024**3):
                    return
                results.extend(rows(draw(name,seed,cache,fleet),name,seed))
            tmp = path.with_suffix('.part')
            tmp.write_bytes(gzip.compress(json.dumps(results,allow_nan=False).encode(),mtime=0))
            tmp.replace(path)
            print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(args.cache,args.folder,args.until.timestamp())
