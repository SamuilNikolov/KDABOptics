"""Falsification test for optical corroboration with a matched bearing shift."""
import argparse
from collections import defaultdict
from dataclasses import replace
import csv
from pathlib import Path
from statistics import median

import numpy as np

from flight import Fleet
from .freshness_trials import SharedCamera,clips,draw,normalize,score,timeline
from .image_support import ImageMonitor,METHODS
from .latency_bank import SHIFTS,histories


def perturb(scene,start,shift):
    """Intervene on delivered bearings in the simulator, never on the detector."""
    position,eye,frames = scene[:3]
    t = np.array([f['t'] for f in frames])
    p = position(t)-eye
    axis = normalize(position(t+.05)-position(t-.05))
    delta = normalize(p+shift*axis)-normalize(p)
    result = []
    for (now,frame),step in zip(scene[5],delta,strict=True):
        if frame['t']<start or not frame['observations']:
            result.append((now,frame))
            continue
        # Move all bearings equally. No use of track truth or model labels.
        obs = [dict(track=o['track'],eye_enu=o['eye_enu'],ray_enu=normalize(
                    np.asarray(o['ray_enu'])+step).tolist()) for o in frame['observations']]
        result.append((now,dict(frame,observations=obs)))
    return result


def replay(scene,start,packets,repeats,shift,paired):
    camera = SharedCamera()
    stream = perturb(scene,start,shift) if paired else scene[5]
    frames = iter(sorted(stream,key=lambda x:x[0]))
    frame = next(frames,None)
    agent = ImageMonitor()
    first = {}
    for now,i in timeline(scene,packets,repeats,1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        f,states = packets[i]
        row = agent.push(replace(f,point=states[shift]),camera,now)
        if row['support'].get('level',False)!=row['image_checked']:
            raise RuntimeError('original image gate mismatch')
        for name,hit in row['support'].items():
            if hit:
                first.setdefault(name,(now-start,scene[7][i]<start,row))
    outcomes = {}
    for name,(delay,early,row) in first.items():
        verified = True
        if name!='motion':
            event = dict(row,t=scene[2][0]['t']+7.,alert=True)
            verified = score(scene,[event],'clean',0)['identity']=='verified'
        outcomes[name] = (delay,bool(early),verified,row['change']['estimate_m'])
    return outcomes


def evaluate(control,original,paired,shift):
    for method in METHODS:
        hit = original.get(method)
        clean = method in control
        matched = method in paired
        good = bool(hit and not clean and not hit[1] and hit[2] and shift*hit[3]>0)
        within = good and abs(hit[3]-shift)<=5.
        yield dict(method=method,control=clean,matched=matched,raw=bool(hit),
                   identity_failed=bool(hit and not hit[2]),correct=good,within5=within,
                   selective=good and not matched,selective5=within and not matched,
                   delay_s=hit[0] if good else None)


def trial(scene,seed,name):
    for profile,start,_,packets,repeats in histories(scene,seed,name):
        if profile not in ('ordinary','hidden'):
            continue
        clean = replay(scene,start,packets,repeats,0,False)
        for s in SHIFTS[1:]:
            original = replay(scene,start,packets,repeats,s,False)
            paired = replay(scene,start,packets,repeats,s,True)
            if original.get('motion')!=paired.get('motion'):
                raise RuntimeError('motion input changed')
            for result in evaluate(clean,original,paired,s):
                yield profile,s,result


def run(folder,first,count):
    records = defaultdict(list)
    fleet = Fleet()
    for seed in range(first,first+count):
        for name in sorted(clips()):
            scene = draw(name,seed,folder,fleet)
            for profile,s,r in trial(scene,seed,name):
                records[profile,s,r['method']].append(r)
        print('Completed',seed,flush=True)
    for (p,s,m),values in sorted(records.items()):
        delays = [r['delay_s'] for r in values if r['delay_s'] is not None]
        yield dict(profile=p,shift=s,method=m,n=len(values),
                   **{k:sum(r[k] for r in values) for k in values[0] if k not in ('delay_s','method')},
                   delay_p50=round(median(delays),4) if delays else '')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--first',type=int,default=630000)
    p.add_argument('--count',type=int,default=16)
    args = p.parse_args()
    if args.output.exists() or not 1<=args.count<=64:
        p.error('use a new filename and 1 to 64 histories')
    results = list(run(args.folder,args.first,args.count))
    with args.output.open('x',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(results)
