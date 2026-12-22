"""Run serial mount-motion probes on stepped Diamond clips. No labels enter inference."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter

import cv2

from .capture_control import input_hashes,verify_source
from .fixed_views import inventory
from .infer import Network
from .mount_motion import MODES,SENSOR,Stabilizer,expose,extract,transform,virtual
from .recordings import read,STORE
from .reserve_protocol import NETWORKS,ROOT,PROJECT,digest,identifier,protocol,write_once
from .reserve_run import commit,verified
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock


def schedule():
    for j,(actor,phase,coat,rec) in enumerate(inventory()):
        for k in (0,1,3,2):
            yield actor,phase,coat,rec,MODES[(j+k)%4]


def manifest():
    plan = protocol('guarded')
    del plan['baseline']
    plan['development_only'] = True
    plan['design'] = dict(condition='Heavy',modes=list(MODES),order=[])
    plan['camera'].update(padded=list(SENSOR),source_width=1920,focal_fraction=.75)
    for module in ('mount_motion','mount_replay','fixed_views','capture_control','material_trials'):
        path = Path(__file__).with_name(module+'.py')
        plan['dependencies'][path.relative_to(PROJECT).as_posix()] = digest(path)
    sources = {}
    for actor,phase,coat,rec,mode in schedule():
        name = f'{actor}_{phase}_{coat}'
        if name not in sources:
            verify_source(read(rec.path/'trial.json'),1024)
            sources[name] = dict(path=rec.path.relative_to(STORE).as_posix(),hashes=input_hashes(rec.path))
        plan['design']['order'].append([name,mode])
    plan['sources'] = sources
    if len(sources)!=20 or len(plan['design']['order'])!=80:
        raise ValueError('incomplete development inputs')
    return plan


def simulate(rec,mode,lens,engine):
    if mode not in MODES:
        raise ValueError('unknown motion mode')
    stabilizer = Stabilizer(mode) if mode in ('flow','phase') else None
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        elapsed = 0. if mode=='steady' else float(t-rec.scene[0])
        start = perf_counter()
        mapping = transform(rec.lenses[0],lens,elapsed)
        sensor = expose(rec.crop(image),mapping)
        exposed = perf_counter()
        shift,score,ok = ((0.,0.),None,True) if stabilizer is None else stabilizer.observe(sensor)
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
        raise ValueError('experiment complete')
    plan = manifest()
    token = identifier(plan)
    if not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
    if read(folder/'plan.json')!=plan:
        raise ValueError('different mount motion experiment')
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    seg,head,mask,second = [ROOT/k for k in NETWORKS[1:]]
    records = {}
    for actor,phase,coat,rec,mode in schedule():
        clip = f'{actor}_{phase}_{coat}'
        key = dict(plan=token,clip=clip,mode=mode)
        path = folder/f'{clip}_{mode}.json'
        if not path.exists():
            lens = virtual(rec.lenses[0])
            engine = Analyzer({0:lens},net,segment=seg,outline=head,pair=(mask,second),**plan['analyzer'])
            frames = simulate(rec,mode,lens,engine)
            del engine
            commit(path,dict(identity=key,frames=frames))
        frames,checksum = verified(path,key)
        verify_clock(rec.scene,frames)
        records[path.name] = checksum
        print(datetime.now(timezone.utc).isoformat(),len(records),path.name,flush=True)
    if len(records)!=80 or manifest()!=plan:
        raise ValueError('incomplete experiment or changed inputs')
    commit(folder/'complete.json',dict(plan=token,records=records))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local development name')
    if args.execute:
        with lock('mount_replay.lock'):
            run(ROOT/args.name)
    else:
        plan = manifest()
        print('Development clips',len(plan['sources']),'replays',len(plan['design']['order']),identifier(plan))
