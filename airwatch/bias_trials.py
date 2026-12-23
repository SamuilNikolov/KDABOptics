"""Independent seeds for the velocity-bias challenge, with paired baselines."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

from flight import Fleet
from .epoch_bias import BiasMonitor
from .epoch_endurance import history
from .epoch_trials import conditions,SHIFTS
from .freshness import Camera,Stream
from .freshness_trials import SharedCamera,draw,clips,timeline,score

MODES = ('step','positive','checked','strong','guard','optical','image')
SHORT = ('cache','async','speed','hidden','rough','burst')
LONG = ('receiver','rough','speed','unmarked')


def flags(row):
    if not row['abrupt_step']:
        return ()
    modes = ['step']
    if row['change']['advantage']>0:
        modes.append('positive')
    if row['bias_checked']:
        modes.append('checked')
    if row['change']['advantage']>9:
        modes.append('strong')
    if row['guarded']:
        modes.append('guard')
    if row['camera_support']:
        modes.append('optical')
    if row['image_checked']:
        modes.append('image')
    return modes


def tape(scene,start,packets,repeats):
    camera = SharedCamera()
    inputs = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    agents = {s:BiasMonitor() for s in SHIFTS}
    first = {s:{} for s in SHIFTS}
    for now,i in timeline(scene,packets,repeats,1):
        if now>scene[2][0]['t']+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        camera.cache.clear()
        f,states = packets[i]
        for s,m in agents.items():
            r = m.push(replace(f,point=states[s]),camera,now)
            for mode in flags(r):
                if mode in first[s]:
                    continue
                identity = 'report'
                if mode in ('optical','image'):
                    event = dict(r,t=scene[2][0]['t']+7.,alert=True)
                    identity = score(scene,[event],'clean',0)['identity']
                first[s][mode] = [round(now-start,6),round(r['change']['estimate_m'],6),
                                  int(scene[7][i]<start),identity]
    return first


def control(length,packets):
    queue = Stream('A')
    camera = Camera()
    monitor = BiasMonitor()
    order = sorted([(f.arrival,0,i) for i,f in enumerate(packets)]+
                   [(f.due,1,i) for i,f in enumerate(packets)])
    results = {k:[] for k in MODES[:5]}
    for now,tick,i in order:
        if now>length:
            break
        if not tick:
            queue.queue(packets[i])
            continue
        for f in queue.ready(now,True):
            r = monitor.push(f,camera,now)
            for m in flags(r):
                results[m].append(round(now,5))
    return results


def run(folder,dest):
    fleet = Fleet()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in range(640,656):
            for name in sorted(clips()):
                scene = draw(name,seed,folder,fleet)
                for p,start,packets,repeats in conditions(scene,name,seed):
                    if p in SHORT:
                        item = dict(seed=seed,path=name,profile=p,first=tape(scene,start,packets,repeats))
                        stream.write(json.dumps(item,separators=(',',':'),allow_nan=False)+'\n')
            for name in sorted(fleet.info)+['level15','level40','level70']:
                for p,length,packets in history(name,fleet,seed):
                    if p in LONG:
                        item = dict(seed=seed,path=name,profile=p,duration=length,alerts=control(length,packets))
                        stream.write(json.dumps(item,separators=(',',':'),allow_nan=False)+'\n')
            print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    args = p.parse_args()
    run(args.folder,args.dest)
