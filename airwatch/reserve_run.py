"""Capture a fixed sequence of visual estimates before computing any reserve scores."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np

from .infer import Network
from .recordings import Recording,read,STORE
from .reserve_protocol import DEST,NETWORKS,ROOT,bind,identifier,write_once
from .run import Analyzer
from .weather_campaign import lock
from .weather_fleet import verify_clock


def infer(recording,engine):
    """Only the active sensor aperture and the scene clock reach the analyzer."""
    frames = []
    last = -1.
    for i,image in recording.frames(decoder_threads=1):
        t = float(recording.scene[i])
        if not np.isfinite(t):
            raise ValueError('invalid scene time')
        if t<=last:
            continue
        last = t
        start = perf_counter()
        observations = engine.step({0:recording.crop(image)},t)
        elapsed = 1000*(perf_counter()-start)
        frames.append(dict(frame=i,t=t,observations=observations,compute_ms=elapsed))
    verify_clock(recording.scene,frames)
    return frames


def execute(plan,path,net,arm):
    recording = Recording(path)
    camera = plan['camera']
    eye = camera['eye']
    lens = recording.lenses[eye]
    if (len(recording.lenses)!=1 or lens.w!=camera['width'] or lens.h!=camera['height']
            or lens.model!=camera['projection'] or recording.fps!=camera['fps']):
        raise ValueError('unexpected camera configuration')
    segment,outline,mask,head = [ROOT/k for k in NETWORKS[1:]]
    engine = Analyzer(recording.lenses,net,segment=segment,outline=outline,pair=(mask,head),
                      **plan[arm])
    return infer(recording,engine)


def commit(path,content):
    """Only complete, fingerprinted records are eligible for reuse."""
    if path.exists():
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as work:
        pending = Path(work)/'pending.json'
        write_once(pending,dict(sha256=identifier(content),data=content))
        pending.rename(path)


def verified(path,identity):
    value = read(path)
    data = value['data']
    if (value['sha256']!=identifier(data) or data['identity']!=identity or not data['frames']):
        raise ValueError('incomplete, changed or mismatched clip record')
    return data['frames'],value['sha256']


def schedule(index):
    return [(clip,arm) for i,clip in enumerate(sorted(index['clips']))
            for arm in (('baseline','analyzer') if i%2==0 else ('analyzer','baseline'))]


def sequence(plan,index,run_one,root):
    if identifier(plan)!=index['protocol']:
        raise ValueError('unexpected protocol')
    dest = root/'observations'
    dest.mkdir(exist_ok=True)
    keys = schedule(index)
    if not keys or (root/'complete.json').exists():
        raise ValueError('empty or completed trial')
    fingerprint = identifier(index)
    records = {}
    for i,(clip,arm) in enumerate(keys):
        identity = dict(index=fingerprint,clip=clip,arm=arm)
        file = dest/f'{i:02d}.json'
        reused = file.exists()
        if not reused:
            frames = run_one(clip,arm)
            if not frames:
                raise ValueError('empty clip')
            commit(file,dict(identity=identity,frames=frames))
        _,checksum = verified(file,identity)
        records.setdefault(clip,{})[arm] = dict(file=file.name,sha256=checksum)
        print('Resumed' if reused else 'Recorded',i+1,'of',len(keys),flush=True)
    return dict(index=fingerprint,records=records)


def run(token):
    if not (DEST/'frozen.json').is_file() or (DEST/'complete.json').exists():
        raise ValueError('expected an uncompleted frozen evaluation')
    with lock('reserve.lock'):
        plan,index = bind(token)
        cv2.setNumThreads(plan['runtime']['opencv_threads'])
        net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
        receipt = sequence(plan,index,lambda clip,arm:execute(plan,STORE/clip,net,arm),DEST)
        # Check for changes during a long replay before permitting the audit.
        bind(token)
        commit(DEST/'complete.json',receipt)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('token')
    a = p.parse_args()
    run(a.token)


if __name__=='__main__':
    main()
