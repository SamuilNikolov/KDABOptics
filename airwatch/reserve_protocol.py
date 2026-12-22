"""Pin a single candidate before enumerating either reserved weather condition."""
import argparse
from datetime import datetime,timezone
from hashlib import sha256,file_digest
import json
from pathlib import Path
import platform

import cv2
import numpy as np

from .recordings import MODELS,WORK,STORE,read
from .weather_data import TEST,MODES,ROOT
from .weather_trials import arguments


PROJECT = Path(__file__).resolve().parents[1]
DEST = WORK/'WeatherReserve'
PRESETS = ('rank','guarded')
NETWORKS = ('Robust811/detail.onnx','Edge811/mask.onnx','TrafficMix811/outline.onnx',
            'Standard811/mask.onnx','Standard811/outline.onnx')


def digest(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')


def identifier(value):
    return sha256(canonical(value)).hexdigest()


def write_once(path,value):
    """Exclusive creation makes an accidental second freeze fail before any change."""
    data = json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n'
    with path.open('x',encoding='utf8',newline='\n') as f:
        f.write(data)


def files():
    from contact import paths
    source = ['sitegeo','optics','flight','ground','runway_view','registration','passage_fit',
              'mesh_audit','contact']
    package = ['run','infer','geometry','recheck','release','recordings','refine','shape','images',
               'track_audit','weather_fleet','weather_trials','weather_data','score','sensor_delta',
               'sweep_delta','reserve_protocol','reserve_run','reserve_audit']
    for name in source:
        yield PROJECT/(name+'.py')
    for name in package:
        yield PROJECT/'airwatch'/(name+'.py')
    for name in ('gear','exterior_groups'):
        yield PROJECT/'Data'/(name+'.json')
    for model in MODELS:
        mesh = 'Fleet/C172P/C172P.obj' if model=='C172P' else paths[model]
        yield PROJECT/'SourceAssets'/mesh
    for j in range(4):
        for i in range(4):
            yield PROJECT/'Sim'/'Content'/'KDABTiles'/f'ground_{j}_{i}.glb'


def options(preset):
    if preset not in PRESETS:
        raise ValueError('unknown weather candidate')
    return dict(method='silhouette',normalize=False,sweep='rank' if preset=='rank' else 'slow_search',
                crop_mode='polarity',history_s=6.,recheck=True,clutter_check=True,startup_margin=True,
                retain=True,sustain=True,release_policy='half_rate',outline_coverage=.5,motion_support=.5,
                min_msl_m=0.,frame_margin=.1,demand_fallback=preset=='guarded',guard_demand=preset=='guarded')


def protocol(preset):
    """This deliberately accesses no evaluation files, including their metadata."""
    import onnxruntime
    import scipy
    import pyproj
    config = options(preset)
    if preset=='rank':
        raise ValueError('rank is the fixed comparator')
    return dict(version=1,candidate=preset,analyzer=config,baseline=options('rank'),
                models={name:digest(ROOT/name) for name in NETWORKS},
                dependencies={p.relative_to(PROJECT).as_posix():digest(p) for p in files()},
                environment=dict(python=platform.python_version(),system=platform.system(),machine=platform.machine(),
                                 numpy=np.__version__,opencv=cv2.__version__,onnxruntime=onnxruntime.__version__,
                                 scipy=scipy.__version__,pyproj=pyproj.__version__),
                camera=dict(width=1280,height=720,eye=0,projection=1,fps=30),
                runtime=dict(backend='cpu',opencv_threads=2,decoder_threads=1,clock='strictly increasing scene time',
                             reset_each_clip=True,reports=False,runway=None),
                design=dict(conditions=list(TEST),phases=list(MODES),actors=list(MODELS)),
                endpoints=['primary and secondary correct, wrong, withheld and missed per projected exposure',
                           'edge, unassigned and duplicate calls','median and p95 angular error on localized observations',
                           'analysis milliseconds and frames above 1000/30 ms, excluding decoding and rendering'])


def freeze(preset,root=DEST):
    plan = protocol(preset)
    token = identifier(plan)
    root.mkdir(parents=True,exist_ok=False)
    write_once(root/'frozen.json',dict(plan=plan,sha256=token,utc=datetime.now(timezone.utc).isoformat()))
    return token


def verify(token,root=DEST):
    receipt = read(root/'frozen.json')
    plan = receipt['plan']
    if token!=receipt['sha256'] or token!=identifier(plan):
        raise ValueError('frozen protocol fingerprint mismatch')
    if token!=identifier(protocol(plan['candidate'])):
        raise ValueError('source, environment, configuration or network changed since selection')
    return plan


def inventory(store):
    """Read only the specified evaluation runs, after a successful protocol check."""
    clips = {}
    for group in TEST:
        for phase in MODES:
            tag = group+'_'+phase
            parent = store/tag
            request = read(parent/'request.json')
            if (request['offline'] is not True or request['arguments']!=arguments(group.removeprefix('WX_'),phase,tag)
                    or read(parent/'state.json')['stage']!='complete'):
                raise ValueError('unexpected weather capture '+tag)
            found = set()
            for video in sorted(parent.glob('*/Live.mp4')):
                folder = video.parent
                actor = read(folder/'trial.json')['actor']
                film = read(folder/'film.json')
                if (actor in found or actor not in MODELS or film['camera_indices']!=[0]
                        or film['output_fps']!=30 or film['frames']!=len(film['serials'])
                        or film['size'][0]!=1280 or film['size'][1]<720 or not video.stat().st_size):
                    raise ValueError('inconsistent trial '+folder.name)
                found.add(actor)
                paths = [video,folder/'timestamps.csv',folder/'trial.json',folder/'film.json',
                         parent/'request.json',parent/'state.json']
                clips[tag+'/'+folder.name] = dict(group=group,phase=phase,actor=actor,
                    files={p.relative_to(store).as_posix():digest(p) for p in paths})
            if found!=set(MODELS):
                raise ValueError('incomplete aircraft set '+tag)
    return clips


def bind(token,root=DEST,store=STORE):
    """Pin inputs before inference. Resuming requires the same candidate and same input bytes."""
    plan = verify(token,root)
    record = dict(protocol=token,clips=inventory(store))
    index = root/'inputs.json'
    if index.exists():
        if canonical(read(index))!=canonical(record):
            raise ValueError('recordings changed after binding')
    else:
        write_once(index,record)
    return plan,record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest='action',required=True)
    for action in ('preview','freeze'):
        commands.add_parser(action).add_argument('candidate',choices=[k for k in PRESETS if k!='rank'])
    commands.add_parser('verify').add_argument('token')
    a = p.parse_args()
    if a.action=='verify':
        print('Verified',verify(a.token)['candidate'],a.token)
    elif a.action=='preview':
        print('Preview only',a.candidate,identifier(protocol(a.candidate)))
    else:
        print('Frozen',a.candidate,freeze(a.candidate))


if __name__=='__main__':
    main()
