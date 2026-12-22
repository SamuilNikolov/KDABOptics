"""Train and replay a double-width Balanced outline on development data only."""
import argparse
from hashlib import sha256
import json
import os
import subprocess
import sys

from .recipe_repeat import RECIPES,check_recipe
from .recordings import read
from .weather_campaign import head,lock,now
from .weather_data import ROOT
from .weather_follow import tasks,metrics,atomic


def plan(seed):
    if seed<1:
        raise ValueError('use a positive training seed')
    model = f'Broad{seed}'
    jobs = {model:head(model,f'Edge{seed}',seed,1.,1.5,width=2)[1]}
    done = {f'Robust{seed}_detector',f'Edge{seed}_segment',f'Balanced{seed}_outline'}
    for name,args in tasks(done):
        if not name.endswith(f'Balanced{seed}'):
            continue
        new = name.replace('Balanced','Broad')
        i = args.index('--name')+1
        args[i] = args[i].replace(name,new)
        args[args.index('--outline')+1] = str(ROOT/model/'outline.onnx')
        jobs[new] = args
    if set(jobs)!={model,'LiveRate'+model,'PaintCheck'+model}:
        raise ValueError('missing paired replay')
    return jobs


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for block in iter(lambda:f.read(2**20),b''):
            h.update(block)
        return h.hexdigest()


def inputs(seed):
    edge = f'Edge{seed}/mask.onnx'
    assets = {k:digest(ROOT/k) for k in (edge,f'Robust{seed}/detail.onnx')}
    meta = {k:read(ROOT/f'{k}{seed}'/'head.json') for k in RECIPES}
    check_recipe(meta,seed,assets[edge])
    expected = dict(meta['Balanced'],width=2)
    cache = expected['cache']
    assets[cache] = digest(ROOT/cache)
    return expected,assets


def receipt(name,args,expected,assets):
    folder = ROOT/name
    if args[0]=='weather_head':
        if read(folder/'head.json')!=expected:
            raise ValueError('unexpected broad training parameters')
        files,stats = ('outline.onnx','head.json'),{}
    else:
        paint = args[0]=='paint_replay'
        files = ('full_paint.csv',) if paint else ('frames.csv','summary.csv')
        stats = metrics(folder,paint)
    return dict(args=args,inputs=assets,outputs={k:digest(folder/k) for k in files},metrics=stats)


def run(seed,execute=False,resume=False):
    jobs = plan(seed)
    expected,base = inputs(seed)
    assets = base
    env = dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for name,args in jobs.items():
        print(now(),name,*(a.replace(str(ROOT),'weather') for a in args),flush=True)
        if not execute:
            continue
        folder = ROOT/name
        marker = folder/'broad.json'
        if marker.exists():
            info = receipt(name,args,expected,assets)
            if read(marker)!=info:
                raise ValueError('stale receipt for '+name)
        else:
            if folder.exists() and not resume:
                raise ValueError('unfinished output, inspect before using --resume')
            subprocess.run([sys.executable,'-u','-m','airwatch.'+args[0],*args[1:]],env=env,check=True)
            info = receipt(name,args,expected,assets)
            if inputs(seed)!=(expected,base) or any(
                    digest(ROOT/k)!=v for k,v in assets.items() if k.endswith('/outline.onnx')):
                raise ValueError('inputs changed during trial')
            atomic(marker,json.dumps(info,allow_nan=False))
        if args[0]=='weather_head':
            assets = {**assets,name+'/outline.onnx':info['outputs']['outline.onnx']}
        print(now(),name,'verified',flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('seed',type=int)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--resume',action='store_true',help='retry an interrupted stage without a receipt')
    a = p.parse_args()
    if a.execute:
        with lock('broad.lock'):
            run(a.seed,True,a.resume)
    else:
        run(a.seed)
