"""Factorial test of monochrome conversion and local contrast on native Heavy clips."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .capture_control import input_hashes,verify_source
from .fixed_views import inventory
from .infer import Network
from .recordings import STORE,Recording,read
from .reserve_protocol import ROOT,NETWORKS,PROJECT,protocol,digest,identifier,write_once
from .reserve_run import commit,verified
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock

MODES = ('luma','midrange','luma_local','midrange_local')
GRID = (12,8)
CLIP_LIMIT = 1.5


class Monochrome:
    """No object, location, known paint or previous image is used."""
    def __init__(self,mode):
        if mode not in MODES:
            raise ValueError('unknown sensor treatment')
        self.midrange = mode.startswith('midrange')
        self.local = cv2.createCLAHE(clipLimit=CLIP_LIMIT,tileGridSize=GRID) if mode.endswith('_local') else None
        self.buffers = None

    def __call__(self,image):
        if image.dtype!=np.uint8 or image.ndim!=3 or image.shape[-1]!=3:
            raise ValueError('expected 8-bit BGR')
        if self.midrange:
            # Reuse only scratch planes. Sweep keeps past output images by reference.
            if self.buffers is None or self.buffers[0].shape!=image.shape[:2]:
                self.buffers = [np.empty(image.shape[:2],np.uint8) for _ in range(4)]
            scratch = self.buffers[3]
            b,g,r = cv2.split(image,self.buffers[:3])
            lo = cv2.min(cv2.min(b,g,dst=scratch),r,dst=scratch)
            hi = cv2.max(cv2.max(b,g,dst=b),r,dst=b)
            gray = cv2.addWeighted(lo,.5,hi,.5,0.)
        else:
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        return self.local.apply(gray) if self.local is not None else gray


def manifest():
    plan = protocol('guarded')
    del plan['baseline']
    plan['development_only'] = True
    plan['camera'].update(width=1920,height=1080)
    plan['analyzer']['reference_gates'] = True
    plan['design'] = dict(condition='Heavy',modes=list(MODES),order=[],
                          clip_limit=CLIP_LIMIT,grid=list(GRID))
    for module in ('contrast_replay','fixed_views','capture_control','material_trials'):
        path = Path(__file__).with_name(module+'.py')
        plan['dependencies'][path.relative_to(PROJECT).as_posix()] = digest(path)
    sources = {}
    for j,(actor,phase,coat,rec) in enumerate(inventory()):
        clip = f'{actor}_{phase}_{coat}'
        verify_source(read(rec.path/'trial.json'),1024)
        sources[clip] = dict(path=rec.path.relative_to(STORE).as_posix(),hashes=input_hashes(rec.path))
        for k in (0,1,3,2):
            plan['design']['order'].append([clip,MODES[(j+k)%4]])
    if len(sources)!=20 or len(plan['design']['order'])!=80:
        raise ValueError('incomplete development inputs')
    return dict(plan,sources=sources)


def simulate(rec,mode,engine):
    convert = Monochrome(mode)
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        active = rec.crop(image)
        if active.shape!=(1080,1920,3):
            raise ValueError('expected an uncropped Full HD aperture')
        start = perf_counter()
        gray = convert(active)
        filtered = perf_counter()
        observations = engine.step({0:gray},t)
        end = perf_counter()
        frames.append(dict(frame=i,t=t,observations=observations,
                           filter_ms=1000*(filtered-start),compute_ms=1000*(end-filtered)))
    verify_clock(rec.scene,frames)
    return frames


def run(folder):
    if (folder/'complete.json').exists():
        raise ValueError('completed experiment')
    plan = manifest()
    token = identifier(plan)
    if not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
    if read(folder/'plan.json')!=plan:
        raise ValueError('different inputs or settings')
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    segment,outline,mask,second = [ROOT/k for k in NETWORKS[1:]]
    records = {}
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
        verify_clock(rec.scene,frames)
        records[path.name] = checksum
        print(datetime.now(timezone.utc).isoformat(),len(records),path.name,flush=True)
    if len(records)!=80 or plan!=manifest():
        raise ValueError('incomplete experiment or changed sources')
    commit(folder/'complete.json',dict(plan=token,records=records))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local development name')
    if args.execute:
        with lock('contrast_replay.lock'):
            run(ROOT/args.name)
    else:
        plan = manifest()
        print('Development clips',len(plan['sources']),'replays',len(plan['design']['order']),identifier(plan))
