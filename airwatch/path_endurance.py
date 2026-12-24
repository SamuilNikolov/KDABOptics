"""Measure false episodes on complete synthetic KDAB circuits without displacements."""
import argparse
from dataclasses import replace
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import time

import numpy as np

from flight import Fleet,sample
from .epoch_demo import load
from .freshness import Camera,Fix,Stream,triple
from .freshness_trials import normalize,signature
from .late_clock import Report
from .latency_run import exclusive,now,save
from .ray_path import METHODS,PathMonitor
from .ray_path_model import Models,DEFAULT
from .receiver_clock import dispatch

CASES = ('declared','local','shared','sparse','rough','speed','calibrated')
START = 780000


def scenarios(fleet,name,seed,duration=None):
    rng = np.random.default_rng(int(signature(['path_endurance',seed,name])[:16],16))
    n = duration or int(fleet.info[name]['period'])
    def position(t):
        return sample(fleet.tracks[name],t+fleet.info[name]['offset'])[:,:3]
    t = np.arange(n)+.5+rng.uniform(-.008,.008,n)
    age = rng.uniform(.03,.16,n)
    phase = (np.arange(n)+rng.integers(100))%100
    stale = (phase>=30)&(phase<50)
    added = stale*rng.uniform(.16,.64)
    stated = np.round(t-np.round(age,1),6)
    epoch = t-age-added
    jitter = rng.normal(0.,.085,n)
    noise = rng.normal(0.,3.,(n,3))
    rho = .9**5
    for i in range(1,n):
        jitter[i] = .15*jitter[i-1]+np.sqrt(1.-.15**2)*jitter[i]
        noise[i] = rho*noise[i-1]+np.sqrt(1.-rho**2)*noise[i]
    actual = epoch-jitter-rng.uniform(-.055,.055)
    points = position(actual)
    speeds = (position(actual+.05)-position(actual-.05))/.1
    axes = speeds/np.maximum(1.,np.linalg.norm(speeds,axis=1)[:,None])
    velocity_noise = rng.normal(0.,.45,(n,3))
    arrivals = t+np.minimum(4.,.35*np.exp(.6*rng.normal(size=n))+.8*(rng.random(n)<.10))
    survivors = np.flatnonzero(rng.random(n)>=.15)
    repeat = rng.random(n)<.12
    side = rng.random(n)
    tag_error = rng.uniform(-.008,.008)+rng.normal(0.,.008,n)
    delivery = rng.lognormal(np.log(.012),.45,n)
    wire = np.minimum(.8*delivery,rng.lognormal(np.log(.003),.35,n))

    eyes = [o['eye_enu'] for e in load('airbus')['frames'] for o in e['data']['observations']]
    eye = np.array(eyes[0])
    stamps = np.arange(15*n)/15.
    rays = normalize(normalize(position(stamps)-eye)+rng.normal(0.,np.deg2rad(.02),(len(stamps),3)))
    ready = stamps+rng.lognormal(np.log(.025),.45,len(stamps))+.09*(rng.random(len(stamps))<.05)
    frames = sorted([(float(a),dict(t=float(b),observations=[dict(track=1,ray_enu=triple(u),
                     eye_enu=triple(eye))])) for a,b,u in zip(ready,stamps,rays,strict=True)],key=lambda x:x[0])
    clocks = {}
    for case in CASES:
        clock = case if case in ('declared','shared','sparse') else 'local'
        if clock not in clocks:
            events = []
            for i in survivors:
                r = Report(str(i),float(t[i]),float(stated[i]),float(arrivals[i]))
                events.append((r.arrival,1,r))
                if repeat[i]:
                    events.append((r.arrival+.85,1,replace(r,arrival=r.arrival+.85)))
                if side[i]>(.55 if clock=='sparse' else .15):
                    capture = epoch[i]+(added[i] if clock=='shared' else 0.)
                    events.append((float(capture+delivery[i]),0,(str(i),float(capture+tag_error[i]),
                                                                float(capture+wire[i]))))
            clocks[clock],_ = dispatch(sorted(events,key=lambda e:e[:2]),
                                        'declared' if clock=='declared' else 'strict')
        disturbed = case in ('rough','calibrated')
        p = points+noise*(2. if disturbed else 1.)
        v = speeds+velocity_noise*(2. if disturbed else 1.)
        if case=='speed':
            v = v+4.*stale[:,None]*axes
        packets = []
        for item in clocks[clock]:
            if item.epoch is None or item.released>n:
                continue
            i = int(item.report.key)
            packets.append(Fix(item.epoch,item.released,triple(p[i]),.6,triple(v[i])))
        yield case,n,frames,packets


def screen(case,n,frames,packets,model):
    camera = Camera()
    agent = PathMonitor(model)
    if case=='calibrated':
        agent.noise = (.09,6.,.90)
    queue = Stream('A')
    times = {k:[] for k in ('motion',*METHODS)}
    index = count = fits = 0
    events = [(f.arrival,0,i) for i,f in enumerate(packets)]+[(f.due,1,i) for i,f in enumerate(packets)]
    for t,tick,i in sorted(events):
        if t>n:
            break
        if not tick:
            queue.queue(packets[i])
            continue
        for f in queue.ready(t,True):
            while index<len(frames) and frames[index][0]<=t:
                a,row = frames[index]
                camera.add(row,a)
                index += 1
            result = agent.push(f,camera,t)
            count += 1
            fits += int(result['change'] is not None)
            if result['bias_checked']:
                times['motion'].append(t)
            for method in result['path_checks']:
                times[method].append(t)
    totals = {k:[len(v),int(bool(v))+sum(b-a>10. for a,b in zip(v,v[1:]))] for k,v in times.items()}
    return dict(case=case,duration=n,released=count,fits=fits,counts=totals)


def design():
    modules = ('path_endurance','ray_path','ray_path_model','ray_change','receiver_clock',
               'epoch_bias','epoch_shift','freshness','late_clock')
    source = {m:sha256(Path(__file__).with_name(m+'.py').read_bytes().replace(
                b'\r\n',b'\n')).hexdigest() for m in modules}
    return dict(sources=source,model=sha256(DEFAULT.read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
                cases=list(CASES),first=START)


def run(folder,until,limit):
    if not time.time()<until<=time.time()+43200 or not 1<=limit<=256:
        raise ValueError('use a deadline within twelve hours and 1 to 256 repetitions')
    folder.mkdir(parents=True,exist_ok=True)
    with exclusive(folder):
        spec = design()
        manifest = folder/'study.json'
        if manifest.exists() and json.loads(manifest.read_text())!=spec:
            raise ValueError('mismatched study')
        if not manifest.exists():
            save(manifest,spec)
        models = Models.load()
        fleet = Fleet()
        for seed in range(START,START+limit):
            dest = folder/f'{seed}.json'
            if dest.exists():
                continue
            start = time.monotonic()
            records = []
            for name in sorted(fleet.info):
                if time.time()>=until or (folder/'STOP').exists() or shutil.disk_usage(folder).free<3*1024**3:
                    return
                for values in scenarios(fleet,name,seed):
                    if time.time()>=until or (folder/'STOP').exists():
                        return
                    records.append(dict(name=name,**screen(*values,models)))
            save(dest,dict(seed=seed,records=records,digest=signature(records),
                           finished=now(),elapsed_s=round(time.monotonic()-start,3)))
            print(seed,now(),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True)
    p.add_argument('--limit',type=int,default=64)
    a = p.parse_args()
    dt = datetime.fromisoformat(a.until)
    if dt.tzinfo is None:
        p.error('include a timezone')
    run(a.folder,dt.timestamp(),a.limit)
