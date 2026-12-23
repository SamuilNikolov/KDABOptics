"""Long simulated receiver runs without injected position shifts at 1 Hz."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .epoch_shift import EpochMonitor,candidate
from .freshness import Camera,Fix,Stream,triple
from .freshness_trials import signature

PROFILES = ('receiver','coarse','rough','calibrated','speed','unmarked','held')
MODES = ('sensitive','gls','strict','step','guard')
REPEATS = 32


def history(name,fleet,seed):
    rng = np.random.default_rng(int(signature(['endurance932',name,seed])[:16],16))
    if name.startswith('level'):
        speed = float(name[5:])
        length = 600
        def path(t):
            return np.column_stack((t*speed,np.zeros_like(t),np.full_like(t,100.)))
    else:
        length = int(fleet.info[name]['period'])
        def path(t):
            return fleet.at(t)[name][:,:3]
    stamp = np.arange(length)+.5+rng.uniform(-.008,.008,length)
    bias = rng.uniform(-.055,.055)
    err = rng.normal(0.,.085,length)
    noise = rng.normal(0.,3.,(length,3))
    for i in range(1,length):
        err[i] = .15*err[i-1]+np.sqrt(1.-.15**2)*err[i]
        rho = .9**5
        noise[i] = rho*noise[i-1]+np.sqrt(1.-rho**2)*noise[i]
    vnoise = rng.normal(0.,.45,(length,3))
    age = rng.uniform(.03,.16,length)
    cycle = (np.arange(length)+int(rng.integers(100)))%100
    stale = (cycle>=30)&(cycle<50)
    extra = stale*rng.uniform(.32,.55)
    actual = stamp-age-extra-err-bias
    p = path(actual)
    v = (path(actual+.05)-path(actual-.05))/.1
    direction = v/np.maximum(np.linalg.norm(v,axis=1)[:,None],1.)
    arrivals = stamp+np.minimum(4.,.35*np.exp(.6*rng.normal(size=length))+.8*(rng.random(length)<.10))
    drop = rng.random(length)<.15
    repeat = rng.random(length)<.12
    for profile in PROFILES:
        quantum = .5 if profile=='coarse' else .1
        measured = age if profile=='unmarked' else age+extra
        epoch = np.minimum(stamp,np.round(stamp-np.round(measured/quantum)*quantum,6))
        scale = 2. if profile in ('rough','calibrated') else 1.
        vel = v+vnoise*scale
        if profile=='speed':
            vel += 4.*stale[:,None]*direction
        points = p+noise*scale
        packets = []
        for i in range(length):
            if drop[i]:
                continue
            j = i-int(cycle[i]-29) if profile=='held' and stale[i] else i
            if j<0:
                continue
            fix = Fix(float(epoch[j]),float(arrivals[i]),triple(points[j]),.6,triple(vel[j]))
            packets.append(fix)
            if repeat[i]:
                packets.append(Fix(fix.t,fix.arrival+.85,fix.point,.6,fix.speed))
        yield profile,length,packets


def run_packets(length,packets,profile):
    queue = Stream('A')
    camera = Camera()
    monitor = EpochMonitor(.09,6.,1.) if profile=='calibrated' else EpochMonitor()
    steps = sorted([(f.arrival,0,i) for i,f in enumerate(packets)]+
                   [(f.due,1,i) for i,f in enumerate(packets)])
    results = {k:[] for k in MODES}
    emitted,evaluated = 0,0
    for now,tick,i in steps:
        if now>length:
            break
        if not tick:
            queue.queue(packets[i])
            continue
        for f in queue.ready(now,True):
            emitted += 1
            r = monitor.push(f,camera,now)
            h = r['change']
            if h is None:
                continue
            evaluated += 1
            decisions = (candidate(h,3.6),r['candidate'],candidate(h,5.1),
                         r['abrupt_step'],r['interpretation']=='beyond_clock_budget')
            for k,ok in zip(MODES,decisions):
                if ok:
                    results[k].append(round(now,5))
    return dict(length=length,released=emitted,eligible=evaluated,episodes=results)


def run(dest):
    fleet = Fleet()
    names = sorted(fleet.info)+['level15','level40','level70']
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in range(REPEATS):
            for name in names:
                for p,length,packets in history(name,fleet,seed):
                    record = dict(seed=seed,name=name,profile=p,**run_packets(length,packets,p))
                    stream.write(json.dumps(record,separators=(',',':'),allow_nan=False)+'\n')
            print(seed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    args = parser.parse_args()
    run(args.dest)
