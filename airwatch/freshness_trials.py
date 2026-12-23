"""Paired offline replays on fixed KDAB measurements and independent analytic crossings."""
import argparse
from bisect import bisect_left,bisect_right
from collections import defaultdict
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from flight import Fleet
from .check_archive import METRICS,read
from .freshness import Camera,Fix,Monitor,RATES,Stream,triple

PROFILES = ('local','network','cached','stale','outage','outside','wide')
METHODS = ('arrival','stamp','guarded','continuous')
CASES = ('clean','side10','side25','side50','up25','radial150')
ONSET = 7.
REPEATS = 8
TAG = 'KDAB-freshness-927-replay-v1'


def signature(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def clips():
    return read(METRICS/'cadence_836'/'manifest.json')['plan']['clips']


def paths():
    return sorted(clips())+[f'cross_{s}_{d}' for s,d in product((15,40,70),(750,2000))]


def normalize(x):
    return x/np.linalg.norm(x,axis=-1,keepdims=True)


def draw(name,seed,folder,fleet):
    rng = np.random.default_rng(int(signature([TAG,name,seed])[:16],16))
    if name.startswith('cross_'):
        _,speed,distance = name.split('_')
        eye = np.zeros(3)
        def position(t):
            return np.column_stack(((t-8)*int(speed),np.full(len(t),int(distance)),80+2*t))
        ft = np.arange(480)/30
        rays = normalize(normalize(position(ft))+rng.normal(0,np.deg2rad(.02),(480,3)))
        frames = [dict(t=float(t),observations=[dict(track=1,eye_enu=eye.tolist(),ray_enu=v.tolist())])
                  for t,v in zip(ft,rays)]
        actor,labels = 'primary',[['primary'] for _ in ft]
    else:
        raw = (folder/(name+'.json')).read_bytes()
        if sha256(raw).hexdigest()!=clips()[name]:
            raise ValueError('changed source recording')
        rec = json.loads(raw)
        eye = np.asarray(rec['eye'])
        actor,labels = rec['actor'],rec['targets']
        frames = rec['optical']
        def position(t):
            return fleet.at(t)[actor][:,:3]
    t0 = frames[0]['t']
    # Share every 10 Hz opportunity, including its camera delays and position noise.
    # A random offset selects a nested 1, 2, 5 and 10 Hz schedule for this draw.
    idx = np.arange(160)
    offset = int(rng.integers(10))
    stamp = t0+(idx+.5)/10+rng.uniform(-.008,.008,len(idx))
    noise = rng.normal(size=(160,3))*3.
    for i in idx[1:]:
        rho = .9**((stamp[i]-stamp[i-1])/.2)
        noise[i] = rho*noise[i-1]+np.sqrt(1-rho**2)*noise[i]
    optical = rng.lognormal(np.log(.025),.45,len(frames))+.09*(rng.random(len(frames))<.05)
    timing = rng.normal(size=160)
    spike,drop,repeat = rng.random((3,160))
    camera = [(f['t']+float(delay),f) for f,delay in zip(frames,optical)]
    schedule = {hz:idx[(idx-offset)%(10//hz)==0] for hz in RATES}
    velocity_noise = rng.normal(0,.45,(160,3))
    return (position,eye,frames,labels,actor,camera,schedule,stamp,noise,timing,spike,drop,repeat,velocity_noise)


def scenario(draw,profile,seed):
    position,eye,frames,_,_,_,schedule,t,noise,timing,spike,drop,repeat,vnoise = draw
    local = profile=='local'
    if profile not in PROFILES:
        raise ValueError('unknown profile')
    elapsed = t-frames[0]['t']
    active = elapsed>=ONSET
    hidden = dict(stale=.5,outage=.5,outside=1.4,wide=1.4).get(profile,0.)
    actual = t-hidden*active
    point = position(actual)
    speed = (position(actual+.05)-position(actual-.05))/.1 + vnoise
    ray = normalize(point-eye)
    side = normalize(np.cross(ray,[0.,0.,1.]))
    change = (-1)**seed*active[:,None]
    delta = dict(clean=np.zeros_like(point),side10=change*10.*side,side25=change*25.*side,
                 side50=change*50.*side,up25=change*np.array([0.,0.,25.]),radial150=change*150.*ray)
    if local:
        delay = .06*np.exp(.35*timing)
    else:
        delay = np.minimum(4.,.35*np.exp(.6*timing)+.8*(spike<.10))
    missing = drop < (.02 if local else .15)
    if profile=='cached':
        # A gateway holds the original, correctly stamped positions longer.
        delay += 1.
    if profile=='outage':
        missing |= active & (elapsed<ONSET+2.)
    packets = {}
    for i in np.where(~missing)[0]:
        fix = Fix(float(t[i]),float(t[i]+delay[i]),triple(point[i]+noise[i]),
                  1.5 if profile=='wide' else .6,triple(speed[i]))
        packets[i] = (fix,{c:triple(point[i]+noise[i]+delta[c][i]) for c in CASES})
    return packets,repeat<(.02 if local else .12)


class SharedCamera(Camera):
    # Cache results only during one common decision time. The frame history is identical.
    def __init__(self):
        super().__init__()
        self.cache = {}

    def compare(self,point,stamp,budget):
        key = point,stamp,budget
        if key not in self.cache:
            self.cache[key] = super().compare(point,stamp,budget)
        return self.cache[key]


def timeline(draw,packets,repeats,hz):
    # Use exact ticks at the release deadlines. Ignore event type when reordering
    # reports, but process frames and reports before a tick at equal time.
    stream = Stream('A',hz)
    events = []
    for i in draw[6][hz]:
        if i not in packets:
            continue
        fix = packets[i][0]
        events.extend(((fix.arrival,0,i),(fix.due,1,i)))
        if repeats[i]:
            events.append((fix.arrival+.85,0,i))
    lookup = {fix.t:i for i,(fix,_) in packets.items()}
    for now,tick,i in sorted(events):
        if tick:
            for fix in stream.ready(now,True):
                yield now,lookup[fix.t]
        else:
            stream.queue(replace(packets[i][0],arrival=now))
    if stream.pending:
        raise ValueError('undrained queue')


def trial(draw,profile,seed):
    packets,repeats = scenario(draw,profile,seed)
    events = defaultdict(list)
    for hz in RATES:
        for now,i in timeline(draw,packets,repeats,hz):
            events[now].append((i,hz))
    camera = SharedCamera()
    inputs = iter(sorted(draw[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    agents = {(hz,c,m):Monitor(hz,m) for hz,c,m in product(RATES,CASES,METHODS)}
    results = defaultdict(list)
    for now,group in sorted(events.items()):
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        camera.cache.clear()
        for i,hz in group:
            fix,states = packets[i]
            for c,m in product(CASES,METHODS):
                k = hz,c,m
                row = agents[k].push(replace(fix,point=states[c]),camera,now)
                results[k].append(row)
    # Evaluation starts only after all online decisions. No association labels upstream.
    for hz,c,m in product(RATES,CASES,METHODS):
        scope = draw[6][hz]
        yield dict(hz=hz,case=c,method=m,scheduled=len(scope),
                   delivered=sum(i in packets for i in scope),
                   duplicates=sum(int(repeats[i]) for i in scope if i in packets),
                   **score(draw,results[hz,c,m],c,seed))


def score(draw,events,c,seed):
    frames,labels,actor = draw[2:5]
    stamps = [f['t'] for f in frames]
    start = stamps[0]+ONSET
    relevant = [r for r in events if r['t']>=start and r['decision_s']<=start+9.]
    early = any(r['alert'] and r['t']<start for r in events)
    useful = [r for r in relevant if r['status'] in ('discrepancy','pending','age_compatible','within_allowance')]
    result = dict(released=len(events),eligible=len(useful),early=int(early),
                  missing=sum(r['status']=='no_coverage' for r in relevant),
                  ambiguous=sum(r['status']=='ambiguous' for r in relevant),
                  unlinked=sum(r['status']=='unlinked' for r in relevant),
                  age_explained=sum(r['status']=='age_compatible' for r in relevant),
                  first_s='',identity='',estimate_right='',estimate_up='',lower_m='',upper_m='')
    first = next((r for r in relevant if r['alert']),None)
    if first:
        left = bisect_left(stamps,first['link_start_s'])
        right = bisect_right(stamps,first['exposure_s'])
        seen = [k for j in range(left,right) for o,k in zip(frames[j]['observations'],labels[j],strict=True)
                if o['track']==first['track']]
        if not seen:
            raise ValueError('missing optical evidence')
        status = 'wrong' if any(k is not None and k!=actor for k in seen) else (
            'verified' if all(k==actor for k in seen) else 'unknown')
        result.update(first_s=round(first['decision_s']-start,6),identity=status,
                      estimate_right=round(first['right_up_m'][0],6),estimate_up=round(first['right_up_m'][1],6),
                      lower_m=round(first['magnitude_interval_m'][0],6),upper_m=round(first['magnitude_interval_m'][1],6))
    return result


def run(folder,out,repeats=REPEATS):
    if out.exists():
        raise FileExistsError(out)
    out.mkdir()
    fleet = Fleet()
    names = paths()
    for i,(seed,name) in enumerate(product(range(repeats),names)):
        begin = perf_counter()
        scene = draw(name,seed,folder,fleet)
        records = [dict(clip=name,seed=seed,profile=p,**row) for p in PROFILES for row in trial(scene,p,seed)]
        record = dict(rows=records,digest=signature(records))
        if i==0:
            print('First sweep',len(records),round(perf_counter()-begin,2),flush=True)
        (out/f'{i:04}.json').write_text(json.dumps(record,allow_nan=False),encoding='utf8')
        if (i+1)%10==0:
            print(i+1,name,round(perf_counter()-begin,2),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--repeats',type=int,default=REPEATS)
    args = p.parse_args()
    run(args.folder,args.out,args.repeats)
