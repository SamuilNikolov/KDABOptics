"""Pair an older state with a current-velocity spatial change of equal along-track size."""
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
from .freshness_trials import draw,signature
from .latency_run import exclusive,save
from .position_bridge import dispatch
from .pulse_trials import schedule,manifest as pulse_manifest
from .revision_trials import clips,sample
from .velocity_tapes import Capture,history

SPLITS = dict(train=(795006,72),test=(796005,108))
PROFILES = ('clean','bias','drift')
ARMS = ('age','spatial','chord')


def matched(current,old,bias):
    """All states use the identical time series of emission epochs and noise.

    Spatial subtracts the along-track component of the age shortfall. Chord
    copies the entire older position but keeps a current velocity. Its inputs
    are exactly those of a position-only age fault with current velocity.
    """
    axis = current['axis']
    delta = ((old['point']-current['point'])*axis).sum(axis=1)
    if not np.array_equal(current['pulse'],old['pulse']):
        raise ValueError('unpaired emission epochs')
    velocity = current['velocity']+bias
    return delta,dict(age=dict(old,velocity=old['velocity']+bias),
                      spatial=dict(current,point=current['point']+delta[:,None]*axis,
                                   velocity=velocity),
                      chord=dict(current,point=old['point'],velocity=velocity))


def rows(scene,name,seed):
    source = {}
    for case,_,data,events,truth in schedule(scene,name,seed):
        if case in ('normal','state_age'):
            source[case] = data,events,truth
        if len(source)==2:
            break
    current,events,truth = source['normal']
    old,other,labels = source['state_age']
    if events!=other or labels!=truth:
        raise ValueError('different observable clocks')
    selected,_,_,_ = dispatch(scene,events,'key_carry')
    # Do not count a repeated physical emission twice. Use only the API
    # token already available for each selected snapshot.
    tokens = {i:o.token for _,kind,i,o in events if kind==1}
    unique,seen = {},set()
    for i,value in selected.items():
        if tokens[i] not in seen:
            unique[i] = value
            seen.add(tokens[i])
    rng = np.random.default_rng(int(signature(['matched_age',name,seed])[:16],16))
    change = rng.uniform(4.,10.)+scene[2][0]['t']
    amplitude = rng.uniform(1.,3.)*rng.choice([-1.,1.])
    t = current['pulse']
    ramp = np.clip(.5*(t-change),0.,1.)
    for case,gain in zip(PROFILES,(np.zeros_like(t),np.ones_like(t),ramp),strict=True):
        # Apply the same additive ENU bias to all three members of this draw.
        delta,arms = matched(current,old,(amplitude*gain)[:,None]*current['axis'])
        first = int(np.flatnonzero(np.linalg.norm(old['point']-current['point'],axis=1)>1e-6)[0])
        onset = float(t[first])
        outcomes = {}
        for key,series in arms.items():
            # The change is already encoded in the source. Only the zero arm
            # is retained, using the same release and image association code.
            outcomes[key] = sample(scene,series,unique,truth,onset,0.,case,seed,name,
                                   factory=Capture,audit=history)['0']
        yield dict(seed=seed,name=name,case=case,events=outcomes,
                   initial_along_m=float(delta[first]))


def manifest():
    return dict(pulse_manifest(),**{m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
        b'\r\n',b'\n')).hexdigest() for m in ('velocity_tapes','matched_age_trials')})


def read(folder,role):
    if json.loads((folder/'design.json').read_text())!=manifest():
        raise ValueError('different replay definition')
    start,count = SPLITS[role]
    for seed in range(start,start+count):
        expected = {(name,c) for name in clips(role) for c in PROFILES}
        rows = json.loads(gzip.decompress((folder/f'{seed}.gz').read_bytes()))
        for r in rows:
            expected.remove((r['name'],r['case']))
            if r['seed']!=seed or tuple(r['events'])!=ARMS:
                raise ValueError('invalid pairing')
            yield r
        if expected:
            raise ValueError('missing trial')


def run(cache,folder,deadline):
    folder.mkdir(exist_ok=True,parents=True)
    with exclusive(folder):
        design = folder/'design.json'
        if design.exists() and json.loads(design.read_text())!=manifest():
            raise ValueError('definition changed')
        if not design.exists():
            save(design,manifest())
        fleet = Fleet()
        for role,(start,count) in SPLITS.items():
            for seed in range(start,start+count):
                path = folder/f'{seed}.gz'
                if path.exists():
                    continue
                results = []
                for name in clips(role):
                    if (time.time()>=deadline or (folder/'STOP').exists() or
                            (folder.parent/'STOP').exists() or shutil.disk_usage(folder).free<12*1024**3):
                        return
                    results.extend(rows(draw(name,seed,cache,fleet),name,seed))
                tmp = path.with_suffix('.part')
                tmp.write_bytes(gzip.compress(json.dumps(results,allow_nan=False).encode(),mtime=0))
                tmp.replace(path)
                print(role,seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    if args.until.tzinfo is None or not 0<args.until.timestamp()-time.time()<=36000.:
        p.error('choose a UTC deadline within ten hours')
    run(args.cache,args.folder,args.until.timestamp())
