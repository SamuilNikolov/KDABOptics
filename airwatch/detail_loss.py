"""Controlled changes in resolved detail on fixed Full HD Diamond exposures."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .infer import Network
from .material_trials import AIRFRAMES,PASSES,COATS,setup,verify
from .recordings import read
from .reserve_protocol import NETWORKS,ROOT,digest,identifier,write_once
from .reserve_run import commit,verified
from .run import Analyzer
from .score import table
from .sensor_delta import validate_clock
from .track_audit import reference_scene
from .weather_campaign import lock
from .weather_fleet import measure,summary


CASES = ('original','area1280','area960','blur1.2')
CONFIG = dict(method='silhouette',reference_gates=True,sweep='rank',crop_mode='polarity',
              history_s=6.,recheck=True,clutter_check=True,startup_margin=True,retain=True,sustain=True)


def sensor(image,case):
    """Preserve output calibration and pixel centers. Transform only the active image."""
    if image.shape!=(1080,1920,3) or image.dtype!=np.uint8:
        raise ValueError('expected a Full HD sensor')
    if case=='original':
        return image
    if case=='blur1.2':
        return cv2.GaussianBlur(image,(9,9),1.2)
    if case not in ('area1280','area960'):
        raise ValueError('unknown detail probe')
    w = int(case[4:])
    smaller = cv2.resize(image,(w,w*9//16),interpolation=cv2.INTER_AREA)
    return cv2.resize(smaller,(1920,1080),interpolation=cv2.INTER_LINEAR)


def plan():
    return dict(cases=list(CASES),config=CONFIG,weights={n:digest(ROOT/n) for n in NETWORKS},
                sources={n:digest(Path(__file__).with_name(n+'.py')) for n in
                         ('detail_loss','run','infer','shape','images','recordings','track_audit',
                          'weather_fleet','geometry','recheck','release','refine','material_trials',
                          'sensor_delta','sweep_delta','reserve_run','reserve_protocol')},
                backend='cpu',opencv=cv2.__version__,threads=1,decoder_threads=1)


def replay(rec,case,net):
    seg,outline,m2,h2 = [ROOT/k for k in NETWORKS[1:]]
    engine = Analyzer(rec.lenses,net,segment=seg,outline=outline,pair=(m2,h2),**CONFIG)
    frames = []
    for i,image in rec.frames(decoder_threads=1):
        t = float(rec.scene[i])
        start = perf_counter()
        view = sensor(rec.crop(image),case)
        middle = perf_counter()
        data = engine.step({0:view},t)
        end = perf_counter()
        frames.append(dict(frame=i,t=t,observations=data,filter_ms=1000*(middle-start),
                           compute_ms=1000*(end-middle)))
    if len(frames)!=540:
        raise ValueError('incomplete video')
    return frames


def timing(frames):
    costs = np.array([[f['compute_ms'],f['filter_ms']] for f in frames])
    if not len(costs) or not np.isfinite(costs).all() or (costs<0).any():
        raise ValueError('invalid frame clocks')
    return dict(ms50=round(float(np.median(costs[:,0])),3),
                ms95=round(float(np.percentile(costs[:,0],95)),3),
                filter_ms50=round(float(np.median(costs[:,1])),3),
                over_budget=int((costs[:,0]>1000/30).sum()))


def results(pool):
    for key,group in sorted(pool.items()):
        actor,phase,coat,role = key
        if set(group)!=set(CASES):
            raise ValueError('missing probe')
        data = [group[c] for c in CASES]
        for case,stats in zip(CASES,summary(data),strict=True):
            change = [(a[0],b[0]) for a,b in zip(data[0],group[case],strict=True)]
            yield dict(actor=actor,phase=phase,coat=coat,role=role,case=case,
                       lost=sum(a=='correct' and b!='correct' for a,b in change),
                       gained=sum(a!='correct' and b=='correct' for a,b in change),
                       new_wrong=sum(a!='wrong' and b=='wrong' for a,b in change),**stats)


def campaign(folder,limit):
    spec = plan()
    if folder.exists():
        if (folder/'complete.json').exists() or read(folder/'plan.json')!=spec:
            raise ValueError('completed run or changed plan')
    else:
        folder.mkdir()
        write_once(folder/'plan.json',spec)
    cv2.setNumThreads(1)
    net = Network(ROOT/NETWORKS[0],backend='cpu')
    pool,times,checks = defaultdict(lambda:defaultdict(list)),[],{}
    sources = {}
    clips = list(product(('blue','white','stock','red','repeat'),PASSES,AIRFRAMES))
    if set(clips)!=set(product(COATS,PASSES,AIRFRAMES)):
        raise ValueError('incomplete finish selection')
    for j,(coat,phase,actor) in enumerate(clips):
        path = verify(setup(actor,phase,coat,stepped=True,edge=1920))
        scene = reference_scene(path)
        rec = scene[0]
        validate_clock(rec.scene,rec.serials)
        if scene[1]!=actor or not scene[2][actor]['visible'].all():
            raise ValueError('unexpected target projection')
        source = {k:digest(path/k) for k in ('Live.mp4','trial.json','timestamps.csv','film.json')}
        sources[path] = source
        expected = None
        order = CASES[j%len(CASES):]+CASES[:j%len(CASES)]
        for case in order:
            filename = f'{actor}_{phase}_{coat}_{case}.json'
            record = folder/filename
            key = dict(plan=identifier(spec),source=source,actor=actor,phase=phase,coat=coat,case=case)
            if not record.exists():
                commit(record,dict(identity=key,frames=replay(rec,case,net)))
            frames,checks[filename] = verified(record,key)
            audit,states = measure(scene,frames)
            if expected is None:
                expected = set(states)
            if states.keys()!=expected:
                raise ValueError('projection mismatch')
            for i,ref in sorted(states):
                role = 'target' if ref==actor else 'secondary'
                for scope in [(actor,phase,coat),(actor,phase,'all'),('all','all',coat),('all','all','all')]:
                    pool[(*scope,role)][case].append(states[i,ref])
            times.append(dict(actor=actor,phase=phase,coat=coat,case=case,**timing(frames),
                              **{k:audit[k] for k in ('edge_calls','duplicate_calls','unexplained_calls')}))
            print(len(times),filename,audit['target_correct'],times[-1]['ms95'],flush=True)
        if limit and j+1==limit and limit<len(clips):
            table(folder/f'first_{limit}.csv',list(results(pool)))
            return
    if spec!=plan() or any(digest(path/k)!=v for path,files in sources.items() for k,v in files.items()):
        raise ValueError('changed inputs')
    table(folder/'summary.csv',list(results(pool)))
    table(folder/'timing.csv',times)
    write_once(folder/'complete.json',dict(plan=identifier(spec),records=checks,
               tables={k:digest(folder/k) for k in ('summary.csv','timing.csv')}))
    print('Done',flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--limit',type=int,choices=range(1,21))
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('use a local experiment name')
    with lock('detail_loss.lock'):
        campaign(ROOT/a.name,a.limit)
