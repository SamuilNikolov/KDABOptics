"""Generate long no-displacement controls with paired optical and position noise."""
from itertools import product

import numpy as np

from flight import sample
from .gap_evidence import Packet
from .joint_controls import replay
from .pass_measurements import EYE,Innovations,PROFILES,measure
from .recordings import MODELS
from .reserve_protocol import identifier

REPEATS = 20
SETTINGS = [(p,'steady') for p in PROFILES]+list(product(
    ('nominal','slow','combined'),('delayed','interrupted','both')))


def tasks():
    for i,a,(p,mode) in product(range(REPEATS),MODELS,SETTINGS):
        yield dict(actor=a,repeat=i,profile=p,mode=mode)


def draw(rng,period):
    n = int(period*5)
    t = (np.arange(n)+.22+rng.uniform(-.065,.065,n))/5.
    return Innovations(t,rng.normal(size=(n,3)),rng.normal(size=(n,2)),
                       rng.normal(size=2),rng.normal(size=n))


def stream(position,z,profile,mode):
    if (profile,mode) not in SETTINGS:
        raise ValueError('unknown exposure condition')
    scene = measure(position,{},z,PROFILES[profile])
    points = scene.points.copy()
    if mode in ('delayed','both'):
        selected = (z.t%60.)>=30.
        points[selected] = scene.delayed[selected]
    for i,(t,u,q,ray) in enumerate(zip(scene.t,scene.exposure,points+scene.noise,
                                       scene.observed,strict=True)):
        missing = mode in ('interrupted','both') and t%20.>=19.
        observation = None if missing else dict(track=1,eye_enu=EYE,ray_enu=ray)
        yield Packet(float(t),float(u),q,i,observation,1)


def episodes(ready,active,available):
    if ready.shape!=active.shape or ready.shape!=available.shape or np.any(active & ~ready):
        raise ValueError('active outside available support')
    edges = np.diff(np.r_[0,active,0].astype(int))
    starts = np.flatnonzero(edges==1)
    stops = np.flatnonzero(edges==-1)
    times = available[starts]
    lengths = stops-starts
    return dict(packets=len(active),eligible=int(ready.sum()),active=int(active.sum()),
                episodes=len(starts),clusters=int((np.diff(times,prepend=-1.e6)>10.).sum()),
                longest=int(lengths.max(initial=0)),runs=lengths.tolist())


def assess(packets,methods):
    data = list(packets)
    ready,active = replay(data)
    available = np.array([p.available for p in data])
    return {m:episodes(ready,active[m],available) for m in methods}


def evaluate(fleet,spec,methods,namespace):
    actor = spec['actor']
    key = identifier([namespace,actor,spec['repeat']])
    z = draw(np.random.default_rng(int(key[:16],16)),fleet.info[actor]['period'])
    samples = stream(lambda t:sample(fleet.tracks[actor],t)[:,:3],z,spec['profile'],spec['mode'])
    return assess(samples,methods)


def validate(spec,data,methods,period):
    if set(data)!=set(methods) or (spec['profile'],spec['mode']) not in SETTINGS:
        raise ValueError('unknown control condition')
    n = int(5*period)
    # At 5 Hz a one-second omission every 20 s removes the final five
    # packets. Every 19 s observed interval starts with five warm-up reports.
    eligible = n-5 if spec['mode'] in ('steady','delayed') else n-int(period/20)*10
    for r in data.values():
        if (r['packets']!=n or r['eligible']!=eligible
                or not 0<=r['clusters']<=r['episodes']<=r['active']<=eligible
                or bool(r['active'])!=bool(r['clusters']) or sum(r['runs'])!=r['active']
                or len(r['runs'])!=r['episodes'] or r['longest']!=max(r['runs'],default=0)
                or any(type(v) is not int or v<1 for v in r['runs'])):
            raise ValueError('inconsistent control exposure')
