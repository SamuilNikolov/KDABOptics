"""Measure residual mount distortion on the same local recorded development frames."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter

import cv2

from . import mount_replay as mount
from .mount_motion import Stabilizer,extract,virtual
from .recordings import Recording,STORE,read
from .reserve_protocol import NETWORKS,ROOT,PROJECT,digest,identifier,write_once
from .reserve_run import commit,verified
from .row_readout import Scan
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock

DELAYS = (0,8,24)


def manifest():
    plan = mount.manifest()
    for module in ('row_readout','row_replay'):
        p = Path(__file__).with_name(module+'.py')
        plan['dependencies'][p.relative_to(PROJECT).as_posix()] = digest(p)
    plan['sources'] = {k:v for k,v in plan['sources'].items() if k.endswith(('_blue','_stock'))}
    order = [[name,DELAYS[(i+j)%3]] for i,name in enumerate(sorted(plan['sources'])) for j in range(3)]
    plan['design'] = dict(condition='Heavy',order=order,registration='flow',clock='midpoint',
                          scene_motion='frozen within frame',readout='top to bottom including border')
    if len(order)!=24:
        raise ValueError('incomplete readout inputs')
    return plan


def simulate(rec,lens,engine,delay):
    scan = Scan(rec.lenses[0],lens,delay)
    stabilizer = Stabilizer('flow')
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        start = perf_counter()
        sensor = scan.expose(rec.crop(image),t-rec.scene[0])
        exposed = perf_counter()
        shift,score,ok = stabilizer.observe(sensor)
        view = extract(sensor,shift)
        registered = perf_counter()
        obs = engine.step({0:view},t)
        end = perf_counter()
        frames.append(dict(frame=i,t=t,observations=obs,shift=list(shift),confidence=score,accepted=ok,
                           synth_ms=1000*(exposed-start),filter_ms=1000*(registered-exposed),
                           compute_ms=1000*(end-registered)))
    verify_clock(rec.scene,frames)
    return frames


def run(folder):
    if (folder/'complete.json').exists():
        raise ValueError('completed study')
    plan = manifest()
    token = identifier(plan)
    if not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
    if read(folder/'plan.json')!=plan:
        raise ValueError('different study')
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = mount.Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    seg,head,mask,second = [ROOT/k for k in NETWORKS[1:]]
    records = {}
    for clip,delay in plan['design']['order']:
        path = folder/f'{clip}_{delay}.json'
        key = dict(plan=token,clip=clip,delay_ms=delay)
        rec = Recording(STORE/plan['sources'][clip]['path'])
        if not path.exists():
            lens = virtual(rec.lenses[0])
            engine = Analyzer({0:lens},net,segment=seg,outline=head,pair=(mask,second),**plan['analyzer'])
            frames = simulate(rec,lens,engine,delay)
            del engine
            commit(path,dict(identity=key,frames=frames))
        frames,checksum = verified(path,key)
        verify_clock(rec.scene,frames)
        records[path.name] = checksum
        print(datetime.now(timezone.utc).isoformat(),len(records),path.name,flush=True)
    if len(records)!=24 or manifest()!=plan:
        raise ValueError('missing recordings or different inputs')
    commit(folder/'complete.json',dict(plan=token,records=records))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local name')
    if args.execute:
        with lock('row_replay.lock'):
            run(ROOT/args.name)
    else:
        plan = manifest()
        print(len(plan['sources']),identifier(plan))
