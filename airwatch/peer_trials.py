"""Composite optical reference tracks for a short-window 1 Hz cache experiment."""
import argparse
from collections import defaultdict
import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,clips,draw,normalize,signature,timeline
from .latency_bank import simulate,SHIFTS,RULES
from .latency_study import summarize
from .peer_clock import PeerTrack,PeerClock,MODES,SETTLE

# Target and peer scenarios. Only the simulation uses these labels.
CONDITIONS = {'shared':('shared','shared'), 'fresh':('fresh','fresh'),
              'target_only':('shared','fresh'), 'peers_only':('fresh','shared'),
              'individual':('shared','individual'), 'peer_distance':('fresh','distance'),
              'one_bad':('shared','one_bad'),'recovery':('recovery','recovery')}
METHODS = ('native',*MODES,'agree','envelope')
SCORES = ('bias','joint','guard_image','contrast')


def schedule(seed):
    rng = np.random.default_rng(seed)
    return float(rng.uniform(5.,8.5)),float(rng.uniform(.16,.64))


def packets(scene,name,seed,condition,*,fraction=1.,shift_offset=0.):
    if not 0.<=fraction<=1. or not np.isfinite(shift_offset):
        raise ValueError('invalid target timing perturbation')
    pos,eye,frames,_,_,_,indices,t,noise,timing,spike,drop,repeat,vnoise = scene
    rng = np.random.default_rng(int(signature(['peer',seed,name])[:16],16))
    idx = indices[1]
    stamp = t[idx]
    onset,change = schedule(seed)
    if condition=='individual':
        onset,change = schedule(int(signature([seed,'individual',name])[:16],16))
    start = float(frames[0]['t']+onset)
    active = stamp>=start
    base = rng.uniform(.03,.16,len(idx))
    epoch = np.minimum(stamp,np.round(stamp-np.round(base,1),6))
    phase = rng.uniform(-.055,.055)
    jitter = rng.normal(0.,.085,len(idx))
    for i in range(1,len(idx)):
        jitter[i] = .15*jitter[i-1]+np.sqrt(1.-.15**2)*jitter[i]
    delay = change*active if condition in ('shared','individual') else np.zeros_like(stamp)
    if condition=='recovery':
        delay = change*(~active)
    actual = stamp-base-phase-jitter-delay*fraction
    speed = (pos(actual+.05)-pos(actual-.05))/.1
    axis = normalize(speed)
    speed += vnoise[idx]
    point = pos(actual)+noise[idx]
    if condition=='distance':
        point -= 25.*axis*active[:,None]
    network = np.minimum(4.,.35*np.exp(.6*timing[idx])+.8*(spike[idx]<.10))
    result = {}
    for j,i in enumerate(idx):
        if drop[i]<.15:
            continue
        f = Fix(float(epoch[j]),float(stamp[j]+network[j]),triple(point[j]),.6,triple(speed[j]))
        shifted = stamp[j]>=start+shift_offset
        states = {s:triple(point[j]+s*axis[j]*shifted) for s in SHIFTS}
        result[i] = f,states
    return start,result,repeat<.12


def votes(scene,source,trace):
    _,raw,repeats = trace
    origin = float(scene[2][0]['t'])
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    agent = PeerTrack(source)
    for now,i in timeline(scene,raw,repeats,1):
        if now>origin+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        vote = agent.push(float(scene[7][i]),raw[i][0],camera,now)
        if vote is not None:
            yield replace(vote,snapshot=vote.snapshot-origin,available=now-origin)


def adjust(scene,source,trace,mode,references):
    _,raw,_ = trace
    if mode=='native':
        return raw,[]
    origin = float(scene[2][0]['t'])
    agent = PeerClock(source,mode)
    corrected,details = {},[]
    def release(i):
        return max(raw[i][0].arrival,float(scene[7][i])+SETTLE)
    for i in sorted(raw,key=release):
        f,states = raw[i]
        now = release(i)
        fixed,n = agent.update(float(scene[7][i])-origin,f.t-origin,now-origin,references)
        epoch = fixed+origin
        corrected[i] = replace(f,t=epoch,arrival=now),states
        details.append((float(scene[7][i]),n,f.t-epoch))
    return corrected,details


def agreement(left,right,guard=False):
    """Two timing hypotheses. Match first indications without consulting their labels.

    Retain the smaller magnitude as a conservative point summary. The optional
    symmetric guard must hold on both branches. Agreement can miss cancellation.
    """
    combined = {}
    for key in left:
        rows = []
        for name in SCORES:
            bit = 1<<RULES.index(name)
            a,b = [next((r for r in source[key] if r[3]&bit),None) for source in (left,right)]
            if a is None or b is None or abs(a[0]-b[0])>2.05:
                continue
            if a[4][1]*b[4][1]<=0:
                continue
            if guard and any(abs(r[4][1])<=.64*r[4][3]+2.*r[4][2] for r in (a,b)):
                continue
            x = min((a[4],b[4]),key=lambda v:abs(v[1]))
            # Onset and link labels are used only for retrospective scoring.
            ident = 'verified' if a[2]==b[2]=='verified' else 'unknown'
            rows.append([max(a[0],b[0]),max(a[1],b[1]),ident,bit,x])
        combined[key] = sorted(rows,key=lambda x:x[0])
    return combined


def cohort(names,seed,folder,fleet):
    # A composite cohort uses one independent tape per ID and per weather and phase.
    # None of the cameras here represent a physical multi-target recording.
    scenes = {n:draw(n,seed,folder,fleet) for n in names}
    all_data,all_votes = {},{}
    for name,scene in scenes.items():
        for condition in ('fresh','shared','individual','distance','recovery'):
            raw = packets(scene,name,seed,condition)
            all_data[name,condition] = raw
            all_votes[name,condition] = list(votes(scene,name,raw))
    for name,scene in scenes.items():
        peers = sorted(set(names)-{name})
        if len(peers)<2:
            raise ValueError('expected at least two independent peers')
        cache = {}
        for condition,(target,others) in CONDITIONS.items():
            trace = all_data[name,target]
            start,_,repeats = trace
            refs = []
            for k,n in enumerate(peers):
                scenario = others if others!='one_bad' else ('distance' if k==seed%len(peers) else 'shared')
                refs.extend(all_votes[n,scenario])
            branches = {}
            for mode in METHODS:
                if mode in ('agree','envelope'):
                    rows = agreement(branches['declared'],branches['linked'],mode=='envelope')
                    yield condition,dict(clip=name,seed=seed,profile=mode,rows=rows),[]
                    continue
                key = target,mode,others if mode not in ('declared','native') else ''
                if key not in cache:
                    corrected,details = adjust(scene,name,trace,mode,refs)
                    raw = simulate(scene,start,corrected,repeats)
                    cache[key] = {str(k):v for k,v in raw.items()},details
                rows,details = cache[key]
                branches[mode] = rows
                rec = dict(clip=name,seed=seed,profile=mode,rows=rows)
                _,change = schedule(seed)
                # Only score correction error after all prospective decisions.
                post = [(n,dt) for stamp,n,dt in details if stamp>=start]
                truth = {'shared':change,'recovery':-change}.get(target,0.)
                yield condition,rec,[(n,abs(dt-truth)) for n,dt in post]


def groups():
    table = defaultdict(list)
    for name in sorted(clips()):
        weather,phase,actor = name.split('_')[1:]
        table[weather,phase].append(name)
    return [names for names in table.values() if len(names)>=3]


def run(folder,first,count):
    fleet = Fleet()
    data = defaultdict(list)
    stats = defaultdict(list)
    for seed in range(first,first+count):
        for names in groups():
            for condition,rec,errors in cohort(names,seed,folder,fleet):
                data[condition].append(rec)
                stats[condition,rec['profile']].extend(errors)
        print('Completed',seed,flush=True)
    for condition,records in data.items():
        for row in summarize(records,{}):
            if row['method'] not in SCORES:
                continue
            values = stats[condition,row['profile']]
            row.update(condition=condition,post=len(values),votes2=sum(n>=2 for n,e in values),
                       age_mae_ms=round(1000.*sum(e for n,e in values)/len(values),2) if values else '')
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--first',type=int,default=620000)
    p.add_argument('--count',type=int,default=8)
    args = p.parse_args()
    if not 1<=args.count<=64 or args.output.exists():
        p.error('use a new file and 1 to 64 seeds')
    results = list(run(args.folder,args.first,args.count))
    with args.output.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(results)
