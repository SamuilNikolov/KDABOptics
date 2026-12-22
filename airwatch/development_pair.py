"""Rehearse both release configurations on WX_Heavy only, without accessing the holdout."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from .infer import Network
from .recordings import STORE,MODELS,read
from .reserve_audit import compare,completed_clips
from .reserve_protocol import protocol,digest,identifier,write_once,NETWORKS
from .reserve_run import execute,sequence,commit
from .score import table
from .weather_campaign import lock
from .weather_data import clips,ROOT,MODES


def manifest():
    plan = protocol('guarded')
    plan['design']['conditions'] = ['WX_Heavy']
    plan['development_only'] = True
    inventory = {}
    for phase in MODES:
        seen = set()
        for path in clips('WX_Heavy',phase):
            if path.parent!=STORE/('WX_Heavy_'+phase):
                raise ValueError('unexpected development location')
            actor = read(path/'trial.json')['actor']
            if actor not in MODELS or actor in seen:
                raise ValueError('unexpected aircraft')
            seen.add(actor)
            key = path.relative_to(STORE).as_posix()
            files = {k:digest(path/k) for k in ('Live.mp4','timestamps.csv','film.json','trial.json')}
            inventory[key] = dict(actor=actor,phase=phase,group='WX_Heavy',files=files)
        if seen!=set(MODELS):
            raise ValueError('missing development aircraft')
    return plan,dict(protocol=identifier(plan),clips=inventory)


def bind(folder,create=False):
    plan,index = manifest()
    if create and not folder.exists():
        folder.mkdir()
        write_once(folder/'plan.json',plan)
        write_once(folder/'inputs.json',index)
    if plan!=read(folder/'plan.json') or index!=read(folder/'inputs.json'):
        raise ValueError('different development inputs or settings')
    return plan,index


def run(folder):
    plan,index = bind(folder,True)
    cv2.setNumThreads(plan['runtime']['opencv_threads'])
    net = Network(ROOT/NETWORKS[0],backend=plan['runtime']['backend'])
    result = sequence(plan,index,lambda clip,arm:execute(plan,STORE/clip,net,arm),folder)
    bind(folder)
    commit(folder/'complete.json',result)


def audit(folder):
    plan,index = bind(folder)
    dest = folder/'audit'
    if dest.exists():
        raise ValueError('existing audit')
    results = compare(completed_clips(folder,index,STORE))
    with TemporaryDirectory(dir=folder) as work:
        stage = Path(work)/'audit'
        stage.mkdir()
        for name,rows in results.items():
            if rows:
                table(stage/(name+'.csv'),rows)
        write_once(stage/'receipt.json',dict(protocol=identifier(plan),inputs=identifier(index),
                   results={p.name:digest(p) for p in sorted(stage.glob('*.csv'))}))
        stage.rename(dest)
    return results['group']


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--execute',action='store_true')
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('provide a local development name')
    if not a.execute:
        plan,index = manifest()
        print('Development clips',len(index['clips']),identifier(plan))
    else:
        with lock('development_pair.lock'):
            folder = ROOT/a.name
            if not (folder/'complete.json').exists():
                run(folder)
            for row in audit(folder):
                print(row,flush=True)
