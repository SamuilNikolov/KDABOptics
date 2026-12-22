"""Native 720p versus Full HD on matched heavy-rain Diamond recordings."""
import argparse
from datetime import datetime,timezone
from itertools import product
from pathlib import Path

import cv2
import numpy as np

from .capture_control import SIZES,conditions,input_hashes,verify_source
from .infer import Network
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .recordings import Recording,STORE,read
from .reserve_protocol import PROJECT,ROOT,NETWORKS,digest,identifier,protocol,write_once
from .reserve_run import commit,execute,verified
from .sensor_delta import camera,validate_clock
from .weather_campaign import lock
from .weather_fleet import verify_clock

ARMS = tuple(product(SIZES,('rank','guarded')))


def schedule():
    # A balanced Latin square also balances immediate predecessor effects.
    for j,case in enumerate(product(AIRFRAMES,PASSES,COATS)):
        for k in (0,1,3,2):
            yield (*case,*ARMS[(j+k)%4])


def match(pair):
    (a,m),(b,n) = pair
    if (m!=n or not np.allclose(a.scene,b.scene,rtol=0,atol=1.1e-8)
            or not np.allclose(camera(a),camera(b),rtol=0,atol=1.e-6)):
        raise ValueError('unmatched conditions, scene time or camera')


def inspect(actor,phase,coat,edge):
    rec = Recording(verify(setup(actor,phase,coat,stepped=True,edge=edge)))
    validate_clock(rec.scene,rec.serials)
    if set(rec.lenses)!={0} or rec.fps!=30 or rec.lenses[0].w!=edge:
        raise ValueError('unexpected active sensor')
    metadata = read(rec.path/'trial.json')
    verify_source(metadata,1024)
    return rec,conditions(metadata)


def name(actor,phase,coat,edge):
    return f'{actor}_{phase}_{coat}_{edge}'


def manifest():
    plan = protocol('guarded')
    plan['development_only'] = True
    plan['design'] = dict(weather='Heavy',phases=list(PASSES),actors=list(AIRFRAMES),
                          coats=list(COATS),order=list(map(list,schedule())))
    plan['camera'] = dict(widths=list(SIZES),eye=0,projection=1,fps=30,cube=1024)
    for key in ('baseline','analyzer'):
        plan[key]['reference_gates'] = True
    for module in ('native_pair','capture_control','material_trials'):
        path = Path(__file__).with_name(module+'.py')
        plan['dependencies'][path.relative_to(PROJECT).as_posix()] = digest(path)
    sources = {}
    for case in product(AIRFRAMES,PASSES,COATS):
        pair = [inspect(*case,edge) for edge in SIZES]
        match(pair)
        for edge,(rec,_) in zip(SIZES,pair):
            sources[name(*case,edge)] = dict(path=rec.path.relative_to(STORE).as_posix(),
                                             hashes=input_hashes(rec.path))
    plan['sources'] = sources
    return plan


def bind(folder,create=False):
    plan = manifest()
    if create and not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
    if read(folder/'plan.json')!=plan:
        raise ValueError('different sources, model or environment')
    return plan


def replay(file,key,scene,run_one):
    if not file.exists():
        frames = run_one()
        verify_clock(scene,frames)
        commit(file,dict(identity=key,frames=frames))
    frames,checksum = verified(file,key)
    verify_clock(scene,frames)
    return checksum


def run(folder):
    if (folder/'complete.json').exists():
        raise ValueError('completed experiment')
    plan = bind(folder,True)
    token = identifier(plan)
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    records = {}
    for j,(actor,phase,coat,edge,method) in enumerate(schedule(),1):
        clip = name(actor,phase,coat,edge)
        path = STORE/plan['sources'][clip]['path']
        config = dict(plan,camera=dict(plan['camera'],width=edge,height=edge*9//16))
        arm = 'baseline' if method=='rank' else 'analyzer'
        key = dict(plan=token,clip=clip,method=method)
        file = folder/f'{clip}_{method}.json'
        records[file.name] = replay(file,key,Recording(path).scene,lambda:execute(config,path,net,arm))
        print(datetime.now(timezone.utc).isoformat(),j,file.name,flush=True)
    bind(folder)
    commit(folder/'complete.json',dict(plan=token,records=records))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--execute',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local development name')
    if args.execute:
        with lock('native_pair.lock'):
            run(ROOT/args.name)
    else:
        plan = manifest()
        print('Development clips',len(plan['sources']),'replays',len(plan['design']['order']),identifier(plan))
