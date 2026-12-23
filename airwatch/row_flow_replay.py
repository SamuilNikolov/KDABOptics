"""Compare an image-only shear fit with a scan-time-aware first-frame correction."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter

import cv2

from .infer import Network
from .mount_motion import virtual
from .recordings import Recording,STORE,read
from .reserve_protocol import NETWORKS,ROOT,PROJECT,digest,identifier,write_once
from .reserve_run import commit,verified
from .row_flow import RowFlow
from .row_readout import Scan
from . import row_replay
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock

ARMS = ('relative','calibrated')
MS = 24


def plan(source):
    spec = row_replay.manifest()
    token = identifier(spec)
    control = read(source/'complete.json')
    if (spec!=read(source/'plan.json') or control['sha256']!=identifier(control['data'])
            or control['data']['plan']!=token or len(control['data']['records'])!=24):
        raise ValueError('inconsistent control')
    spec['control'] = dict(plan=token,source=digest(source/'complete.json'))
    for module in ('row_flow','row_flow_replay'):
        p = Path(__file__).with_name(module+'.py')
        spec['dependencies'][p.relative_to(PROJECT).as_posix()] = digest(p)
    spec['design'].update(ms=MS,registration='affine from flow',order=[
        [name,mode] for i,name in enumerate(sorted(spec['sources']))
        for mode in (ARMS if i%2==0 else ARMS[::-1])])
    return spec


def replay(rec,lens,engine,mode):
    if mode not in ARMS:
        raise ValueError('unexpected estimate')
    flow = RowFlow(MS if mode=='calibrated' else None)
    scan = Scan(rec.lenses[0],lens,MS)
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        start = perf_counter()
        sensor = scan.expose(rec.crop(image),t-rec.scene[0])
        a = perf_counter()
        view,shift,slope,confidence,ok = flow.correct(sensor,t)
        b = perf_counter()
        obs = engine.step({0:view},t)
        end = perf_counter()
        frames.append(dict(frame=i,t=t,observations=obs,shift=list(shift),slope=slope,
                           accepted=ok,confidence=confidence,synth_ms=1000*(a-start),
                           filter_ms=1000*(b-a),compute_ms=1000*(end-b)))
    verify_clock(rec.scene,frames)
    return frames


def run(source,folder):
    spec = plan(source)
    if not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',spec)
    if read(folder/'plan.json')!=spec or (folder/'complete.json').exists():
        raise ValueError('inconsistent or completed trial')
    token = identifier(spec)
    cv2.setNumThreads(spec['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=spec['runtime']['backend'])
    seg,head,mask,second = [ROOT/k for k in NETWORKS[1:]]
    records = {}
    for clip,mode in spec['design']['order']:
        rec = Recording(STORE/spec['sources'][clip]['path'])
        path = folder/f'{clip}_{mode}.json'
        key = dict(plan=token,clip=clip,mode=mode)
        if not path.exists():
            lens = virtual(rec.lenses[0])
            engine = Analyzer({0:lens},net,segment=seg,outline=head,pair=(mask,second),**spec['analyzer'])
            frames = replay(rec,lens,engine,mode)
            del engine
            commit(path,dict(identity=key,frames=frames))
        frames,checksum = verified(path,key)
        verify_clock(rec.scene,frames)
        records[path.name] = checksum
        print(datetime.now(timezone.utc).isoformat(),len(records),path.name,flush=True)
    if len(records)!=16 or plan(source)!=spec:
        raise ValueError('changed sources or missing replay')
    commit(folder/'complete.json',dict(plan=token,records=records))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.source.isidentifier() or not args.name.isidentifier():
        parser.error('use local names')
    if args.execute:
        with lock('row_flow.lock'):
            run(ROOT/args.source,ROOT/args.name)
    else:
        print(identifier(plan(ROOT/args.source)))
