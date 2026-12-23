"""Prepare synchronized optical records, separate simulated reports and scoring labels."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from sitegeo import llh
from . import native_pair, reserve_protocol as protocol
from .integrity import motion
from .recordings import STORE, MODELS, read
from .reserve_audit import completed_clips
from .reserve_run import verified
from .track_audit import reference_scene,associate
from .weather_data import ROOT
from .weather_fleet import verify_clock

IDS = {m:f'S{i:02}' for i,m in enumerate(MODELS,1)}


def inputs():
    token = read(protocol.DEST/'frozen.json')['sha256']
    _,index = protocol.bind(token)
    for clip,group,scene,frames in completed_clips(protocol.DEST,index,STORE):
        yield group,index['clips'][clip]['phase'],scene,frames['analyzer']
    folder = ROOT/'NativePair811'
    plan = native_pair.bind(folder)
    tag = protocol.identifier(plan)
    receipt = read(folder/'complete.json')
    if protocol.identifier(receipt['data'])!=receipt['sha256'] or receipt['data']['plan']!=tag:
        raise ValueError('invalid native completion record')
    for actor in native_pair.AIRFRAMES:
        for phase in native_pair.PASSES:
            clip = native_pair.name(actor,phase,'stock',1280)
            source = STORE/plan['sources'][clip]['path']
            path = folder/f'{clip}_guarded.json'
            frames,checksum = verified(path,dict(plan=tag,clip=clip,method='guarded'))
            if receipt['data']['records'][path.name]!=checksum:
                raise ValueError('changed native observations')
            yield 'WX_Heavy',phase,reference_scene(source),frames


def prepare(group,phase,scene,frames):
    rec,actor,truth = scene
    verify_clock(rec.scene,frames)
    if rec.lenses[0].w!=1280:
        raise ValueError('expected a native 720p sensor')
    # Freeze optical velocity first. Simulator labels are unavailable to the tracker.
    processed = list(motion(frames))
    _,links = associate(rec,actor,truth,frames)
    references = {(r['frame'],r['track']):IDS.get(r['reference']) for r in links}
    stamps = np.array([f['t'] for f in frames])
    indices = [f['frame'] for f in frames]
    packets = [[] for _ in frames]
    for name,key in IDS.items():
        states = truth[name]['state'][indices]
        coordinates = llh(states[:,:3])
        rates = np.diff(states[:,:3],axis=0)/np.diff(stamps)[:,None]
        for n,(stamp,state,coord) in enumerate(zip(stamps,states,coordinates,strict=True)):
            row = dict(id=key,t=float(stamp),lon=float(coord[0]),lat=float(coord[1]),h=float(coord[2]),
                       model=name,heading_deg=float(state[3]),pitch_deg=float(state[4]),roll_deg=float(state[5]))
            if n:
                rate = rates[n-1]
                row.update(ground_speed_mps=float(np.hypot(*rate[:2])),vertical_speed_mps=float(rate[2]))
            packets[n].append(row)
    samples = []
    # Use the first available camera exposure at or after each 200 ms tick.
    ticks = np.searchsorted(stamps,stamps[0]+np.arange(0,16,.2))
    if len(set(ticks))!=80 or ticks[-1]>=len(frames):
        raise ValueError('insufficient distinct exposures')
    for n in ticks:
        f,obs = processed[n]
        i = f['frame']
        samples.append(dict(t=f['t'],frame=i,observations=obs,reports=packets[n],
                            reference=[references[i,o['track']] for o in obs],
                            projected=[IDS[k] for k in MODELS if truth[k]['visible'][i]],
                            aspect_deg=float(truth[actor]['aspect'][i]),
                            range_m=float(truth[actor]['distance'][i])))
    return dict(group=group,actor=actor,phase=phase,target=IDS[actor],samples=samples,
                eye=rec.lenses[0].eye.tolist(),frames_sha256=protocol.identifier(frames))


def build(folder):
    if folder.exists():
        raise FileExistsError(folder)
    with TemporaryDirectory(dir=folder.parent) as temp:
        work = Path(temp)/'inputs'
        work.mkdir()
        hashes = {}
        for group,phase,scene,frames in inputs():
            data = prepare(group,phase,scene,frames)
            name = f'{group}_{phase}_{scene[1]}.json'
            protocol.write_once(work/name,data)
            hashes[name] = protocol.digest(work/name)
            print(name,flush=True)
        if len(hashes)!=24:
            raise ValueError('missing clip')
        protocol.write_once(work/'manifest.json',dict(clips=hashes,code=protocol.digest(Path(__file__))))
        work.rename(folder)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    build(p.parse_args().folder)
