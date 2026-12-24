"""1 Hz snapshot polling from a distinct stream of synthetic position messages."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import draw,normalize,signature
from .late_trials import OFFSETS
from .position_join import Match,Observation,STRATEGIES,vector_tag
from .position_bridge import dispatch,MODES
from .ray_path_trials import responses,views
from .ray_path_model import Models
from .ray_path_eval import first

PROFILES = ('stable','step','recovery','skew','burst','slow','dense','shared')
START,COUNT = 781002,36
BRIDGE_START,BRIDGE_COUNT = 782001,72
METHODS = ('level','path_level','logistic')


def series(scene,name,seed,hz):
    position,frames = scene[0],scene[2]
    rng = np.random.default_rng(int(signature(['position_join',seed,name,hz])[:16],16))
    start = frames[0]['t']
    phase = rng.uniform(0.,1.)
    pulse = start+(np.arange(-4*hz,18*hz)+phase+rng.uniform(-.10,.10,22*hz))/hz
    n = len(pulse)
    jitter = rng.normal(0.,.085,n)
    noise = rng.normal(0.,3.,(n,3))
    for i in range(1,n):
        dt = pulse[i]-pulse[i-1]
        a,b = .15**dt,.9**(dt/.2)
        jitter[i] = a*jitter[i-1]+np.sqrt(1.-a*a)*jitter[i]
        noise[i] = b*noise[i-1]+np.sqrt(1.-b*b)*noise[i]
    actual = pulse-rng.uniform(-.055,.055)-jitter
    point = position(actual)+noise
    motion = (position(actual+.05)-position(actual-.05))/.1
    axis = normalize(motion)
    velocity = motion+rng.normal(0.,.45,(n,3))
    tags = [vector_tag(v) for v in velocity]
    tokens = rng.choice(2**30,size=n,replace=False)
    return dict(pulse=pulse,point=point,axis=axis,velocity=velocity,tags=tags,tokens=tokens,
                loss=rng.random(n),skew=rng.random(n),transit=rng.lognormal(np.log(.003),.35,n),
                queue=rng.lognormal(np.log(.009),.45,n))


def schedules(scene,name,seed,profiles=PROFILES):
    rng = np.random.default_rng(int(signature(['snapshot_join',seed,name])[:16],16))
    switch = scene[2][0]['t']+rng.uniform(5.,8.5)
    extra = rng.uniform(.16,.64)
    onset = switch+OFFSETS[(seed//3)%3]
    sources = {}
    for case in profiles:
        hz = {'slow':1,'dense':4}.get(case,2)
        if hz not in sources:
            sources[hz] = series(scene,name,seed,hz)
        source = sources[hz]
        stamps = source['pulse']
        def hidden(t):
            if case=='stable':
                return 0.
            return extra*float(t<switch if case=='recovery' else t>=switch)
        events = []
        truth = {}
        for j,p in enumerate(stamps):
            if source['loss'][j]<.15 or (case=='burst' and switch-1.<=p<switch+2.):
                continue
            # The shared-fault arm timestamps a delayed copy, even on exact keys.
            receipt = p+source['transit'][j]+(hidden(p) if case=='shared' else 0.)
            obs = Observation(float(receipt-.003),source['tags'][j],int(source['tokens'][j]))
            events.append((float(receipt+source['queue'][j]),0,j,obs))
        for i in scene[6][1]:
            if scene[11][i]<.15:
                continue
            snapshot = scene[7][i]
            cutoff = snapshot-hidden(snapshot)
            j = int(np.searchsorted(stamps,cutoff,side='right')-1)
            age = round(float(cutoff-stamps[j]),1)
            t = snapshot-age
            travel = min(4.,.35*np.exp(.6*scene[9][i])+.8*(scene[10][i]<.10))
            arrival = float(snapshot+travel)
            mismatch = int(case=='skew' and source['skew'][j]<.25)
            obs = Observation(float(t),source['tags'][j-mismatch],int(source['tokens'][j]))
            events.append((arrival,1,int(i),obs))
            if scene[12][i]<.12:
                events.append((arrival+.85,1,int(i),obs))
            truth[int(i)] = j
        yield case,onset,source,sorted(events,key=lambda e:e[:2]),truth


def align(scene,events,mode):
    """No source indices, onset, fault, ground truth or position in the matcher."""
    matcher = Match(mode)
    selected = {}
    seen = set()
    for now,kind,i,obs in events:
        if now>scene[2][0]['t']+16.:
            break
        if kind==0:
            matcher.observe(now,obs)
        else:
            if i in seen:
                continue
            seen.add(i)
            epoch = matcher.choose(now,float(scene[7][i]),obs)
            if epoch is not None and now-epoch<=3.:
                selected[i] = float(epoch),now
    return selected,matcher.log


def evaluate(scene,onset,source,events,truth,mode,model,cache,bridge=False):
    if bridge and mode!='declared':
        selected,log,direct,wait = dispatch(scene,events,mode)
    else:
        selected,log = align(scene,events,mode)
        direct,wait = set(selected) if mode!='declared' else set(),0.
    history = tuple(selected.items())
    if history not in cache:
        times = scene[7].copy()
        packets = {}
        for i,(t,arrival) in selected.items():
            j = truth[i]
            times[i] = source['pulse'][j]
            p = source['point'][j]
            f = Fix(t,arrival,triple(p),.6,triple(source['velocity'][j]))
            # The same source message always has the same payload, even when
            # two snapshots include it. Onset refers to the source event.
            delta = 25.*source['axis'][j] if times[i]>=onset else 0.
            packets[i] = f,{0:f.point,25:triple(p+delta)}
        # The time array is used only by the scorer to flag pre-change fixes.
        scored = (*scene[:7],times,*scene[8:])
        answers = {}
        for shift in (0,25,-25):
            results = first(responses(scored,packets,onset,shift,scene[5]),model)
            answers[str(shift)] = {m:[r['delay'],r['early'],r['verified'],r['estimate']]
                                   for m,r in results.items() if m in METHODS}
        cache[history] = answers
    origin = {obs.epoch:j for _,kind,j,obs in events if kind==0}
    wrong = sum(origin[selected[i][0]]!=truth[i] for i in direct) if mode!='declared' else None
    error = sum(abs(t-source['pulse'][truth[i]]) for i,(t,_) in selected.items())
    result = dict(arms=cache[history],reports=len(truth),used=len(selected),error=error,wrong=wrong,
                  ambiguous=log['ambiguous'],same=log['same_capture'])
    if bridge:
        result.update(direct=len(direct),wait=wait)
    return result


def run(cache,folder,start,count,bridge=False):
    folder.mkdir(parents=True,exist_ok=False)
    model = Models.load()
    fleet = Fleet()
    for seed in range(start,start+count):
        with gzip.open(folder/f'{seed}.gz','xt',encoding='utf8',compresslevel=2) as f:
            for name in views('test'):
                scene = draw(name,seed,cache,fleet)
                for case,onset,source,events,truth in schedules(scene,name,seed):
                    reuse = {}
                    for mode in (('declared',*MODES) if bridge else STRATEGIES):
                        data = evaluate(scene,onset,source,events,truth,mode,model,reuse,bridge)
                        row = dict(data,seed=seed,case=case,clip=name,mode=mode)
                        f.write(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n')
        print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--start',type=int)
    p.add_argument('--count',type=int)
    p.add_argument('--bridge',action='store_true')
    a = p.parse_args()
    if a.start is None:
        a.start = BRIDGE_START if a.bridge else START
    if a.count is None:
        a.count = BRIDGE_COUNT if a.bridge else COUNT
    if a.count<=0 or a.count%9:
        p.error('use a positive multiple of nine seeds')
    run(a.cache,a.folder,a.start,a.count,a.bridge)
