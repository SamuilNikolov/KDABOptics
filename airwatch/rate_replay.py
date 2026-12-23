"""Fixed-budget time sampling on the same native Full HD development exposures."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .infer import Network
from . import native_pair as native
from .recordings import Recording,STORE,read
from .reserve_protocol import ROOT,PROJECT,NETWORKS,digest,identifier,write_once
from .reserve_run import commit,verified
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock

MODES = ('regular10','regular15','burst15','periodic24')


def selected(mode,i):
    if mode=='regular10':
        return i%3==0
    if mode=='regular15':
        return i%2==0
    if mode=='burst15':
        return i%12<6
    if mode=='periodic24':
        return i%5!=4
    raise ValueError('unknown sampling rate')


def manifest(source):
    plan = native.bind(source)
    receipt = read(source/'complete.json')
    token = identifier(plan)
    if (receipt['sha256']!=identifier(receipt['data']) or receipt['data']['plan']!=token
            or len(receipt['data']['records'])!=80):
        raise ValueError('invalid native comparison')
    plan['control'] = dict(plan=token,source=digest(source/'complete.json'))
    del plan['baseline']
    plan['camera'] = dict(width=1920,height=1080,eye=0,projection=1,fps=30,cube=1024)
    plan['dependencies'][Path(__file__).relative_to(PROJECT).as_posix()] = digest(Path(__file__))
    plan['sources'] = {k:v for k,v in plan['sources'].items() if k.endswith('_1920')}
    order = [[name,MODES[(j+k)%4]] for j,name in enumerate(sorted(plan['sources'])) for k in (0,1,3,2)]
    plan['design'] = dict(weather='Heavy',order=order,
                          sampled={m:[i for i in range(540) if selected(m,i)] for m in MODES})
    if len(order)!=80:
        raise ValueError('missing Full HD controls')
    return plan


def check(clock,frames,mode):
    verify_clock(clock,frames)
    if len(frames)!=540:
        raise ValueError('expected all source exposures')
    for r in frames:
        ms = r['compute_ms']
        if selected(mode,r['frame']):
            if ms is None or not np.isfinite(ms) or ms<0:
                raise ValueError('missing analysis duration')
        elif ms is not None or r['observations']:
            raise ValueError('unexpected result on an unsampled exposure')


def simulate(rec,mode,engine):
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        observations,ms = [],None
        if selected(mode,i):
            active = rec.crop(image)
            if active.shape!=(1080,1920,3):
                raise ValueError('expected a native Full HD aperture')
            start = perf_counter()
            observations = engine.step({0:active},t)
            ms = 1000*(perf_counter()-start)
        frames.append(dict(frame=i,t=t,observations=observations,compute_ms=ms))
    check(rec.scene,frames,mode)
    return frames


def run(source,folder):
    if (folder/'complete.json').exists():
        raise ValueError('completed experiment')
    plan = manifest(source)
    token = identifier(plan)
    if not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
    if read(folder/'plan.json')!=plan:
        raise ValueError('changed input or configuration')
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    segment,outline,mask,second = [ROOT/k for k in NETWORKS[1:]]
    results = {}
    for clip,mode in plan['design']['order']:
        rec = Recording(STORE/plan['sources'][clip]['path'])
        key = dict(plan=token,clip=clip,mode=mode)
        path = folder/f'{clip}_{mode}.json'
        if not path.exists():
            engine = Analyzer(rec.lenses,net,segment=segment,outline=outline,pair=(mask,second),**plan['analyzer'])
            frames = simulate(rec,mode,engine)
            del engine
            commit(path,dict(identity=key,frames=frames))
        frames,checksum = verified(path,key)
        check(rec.scene,frames,mode)
        results[path.name] = checksum
        print(datetime.now(timezone.utc).isoformat(),len(results),path.name,flush=True)
    if len(results)!=80 or manifest(source)!=plan:
        raise ValueError('incomplete study or inputs changed')
    commit(folder/'complete.json',dict(plan=token,records=results))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('use local experiment names')
    if args.execute:
        with lock('rate_replay.lock'):
            run(ROOT/args.source,ROOT/args.name)
    else:
        plan = manifest(ROOT/args.source)
        print('Full HD inputs',len(plan['sources']),'passes',len(plan['design']['order']),identifier(plan))
