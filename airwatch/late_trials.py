"""Independent asynchronous tag and report delivery on the fixed KDAB recordings."""
import argparse
from collections import defaultdict
import csv
from dataclasses import replace
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import Fix,triple
from .freshness_trials import clips,draw,normalize,signature
from .late_clock import DelayedClock,Report,HOLDS,FIXED
from .latency_bank import simulate,SHIFTS
from .latency_study import summarize

PROFILES = ('stable','step','recovery','gradient','noisy','sparse','burst','mispaired',
            'shared','reference_jump')
AMOUNTS = (10,40,65)
OFFSETS = (0.,-2.,2.)


def design(scene,name,seed):
    """Create independent position, delivery and timing errors once per clip."""
    pos,_,frames,_,_,_,schedule,t,noise,timing,spike,drop,repeat,vnoise = scene
    rng = np.random.default_rng(int(signature(['arrival_clock',seed,name])[:16],16))
    idx = schedule[1]
    stamp = t[idx]
    n = len(idx)
    start = float(frames[0]['t']+rng.uniform(5.,8.5))
    switch = stamp>=start
    base = rng.uniform(.03,.16,n)
    change = rng.uniform(.16,.64)
    ramp = np.clip((stamp-start)/rng.uniform(2.,6.),0.,1.)
    stated = np.minimum(stamp,np.round(stamp-np.round(base,1),6))
    common = rng.uniform(-.055,.055)
    jitter = rng.normal(0.,.085,n)
    for j in range(1,n):
        jitter[j] = .15*jitter[j-1]+np.sqrt(1.-.15**2)*jitter[j]
    transport = np.minimum(4.,.35*np.exp(.6*timing[idx])+.8*(spike[idx]<.10))
    tag_time = stamp+rng.lognormal(np.log(.40),.62,n)+.85*(rng.random(n)<.1)
    tag_loss = rng.random(n)
    tag_noise = rng.normal(size=n)
    mix = rng.random(n)
    onset = start+OFFSETS[(seed//3)%3]
    small = AMOUNTS[seed%3]
    shifts = (0,25,-25,small,-small)
    for p in PROFILES:
        delay = change*switch
        if p in ('stable','reference_jump'):
            delay = np.zeros(n)
        if p=='recovery':
            delay = change*(~switch)
        if p=='gradient':
            delay = change*ramp
        receiver = stamp-base-delay
        actual = receiver-common-jitter
        point = pos(actual)+noise[idx]
        velocity = (pos(actual+.05)-pos(actual-.05))/.1
        axis = normalize(velocity)
        velocity += vnoise[idx]
        by_index,truth,events = {},{},[]
        for j,i in enumerate(idx):
            key = str(i)
            if drop[i]>=.15:
                f = Fix(float(stated[j]),float(stamp[j]+transport[j]),triple(point[j]),
                        .6,triple(velocity[j]))
                states = {s:triple(point[j]+amount*axis[j]*(stamp[j]>=onset))
                          for s,amount in zip(SHIFTS,shifts,strict=True)}
                by_index[i] = f,states
                truth[i] = float(receiver[j])
                report = Report(key,float(stamp[j]),f.t,f.arrival)
                events.append((f.arrival,1,report))
                if repeat[i]<.12:
                    events.append((f.arrival+.85,1,replace(report,arrival=f.arrival+.85)))
            if tag_loss[j]<(.575 if p=='sparse' else .15):
                continue
            if p=='burst' and start-1.<=stamp[j]<start+2.:
                continue
            tag = receiver[j]+tag_noise[j]*(.15 if p=='noisy' else .05)
            if p=='shared':
                tag = stated[j]+tag_noise[j]*.05
            if p=='reference_jump':
                tag -= switch[j]*change
            tag = min(tag,stamp[j])
            if p=='mispaired':
                if mix[j]<.08:
                    tag -= .4
                elif mix[j]<.12:
                    tag -= 1.
                elif mix[j]<.16:
                    tag += 1.
            events.append((float(tag_time[j]),0,(key,float(tag))))
        yield p,onset,shifts,by_index,truth,sorted(events,key=lambda x:x[:2])


def dispatch(events,mode):
    clock = DelayedClock(mode)
    emitted = []
    for now,kind,data in events:
        emitted.extend(clock.release(now))
        if kind==0:
            clock.tag(*data,now)
        else:
            clock.report(data)
    if clock.pending:
        emitted.extend(clock.release(max(clock.pending.values()),True))
    return emitted


def replay(scene,name,seed,modes=FIXED,profiles=PROFILES):
    cache = {}
    no_repeats = np.zeros(len(scene[7]),bool)
    end = scene[2][0]['t']+16.
    for p,onset,shifts,base,truth,events in design(scene,name,seed):
        if p not in profiles:
            continue
        for mode in modes:
            releases = dispatch(events,mode)
            samples = {}
            errors = []
            hold = 0.
            matches = 0
            for e in releases:
                i = int(e.report.key)
                if e.released>end:
                    continue
                matches += int(e.matched)
                if e.epoch is None:
                    continue
                f,states = base[i]
                samples[i] = replace(f,t=e.epoch,arrival=e.released),states
                errors.append(abs(e.epoch-truth[i]))
                hold += e.released-e.report.arrival
            # Conditions that differ only in tag delivery may have identical
            # released target histories. Verify every input before reusing one.
            key = tuple((i,f,tuple(states.items())) for i,(f,states) in samples.items())
            if key not in cache:
                cache[key] = simulate(scene,onset,samples,no_repeats)
            rows = {str(s):cache[key][k] for k,s in zip(SHIFTS,shifts,strict=True)}
            yield p,dict(clip=name,seed=seed,profile=mode,rows=rows),len(base),matches,errors,hold


def run(folder,first,count,modes=FIXED,profiles=PROFILES):
    fleet = Fleet()
    totals,receipts = defaultdict(list),defaultdict(list)
    for seed in range(first,first+count):
        for name in sorted(clips()):
            scene = draw(name,seed,folder,fleet)
            for p,r,n,matches,errors,hold in replay(scene,name,seed,modes,profiles):
                receipts[p,r['profile']].append((n,matches,len(errors),sum(errors),hold))
                # Store first responses only. None of the methods below uses a model.
                for s,seq in r['rows'].items():
                    seen,first_hits = 0,[]
                    for item in seq:
                        if item[3]&~seen:
                            first_hits.append(item)
                            seen |= item[3]
                    r['rows'][s] = first_hits
                totals[p].append(r)
        print('Completed',seed,flush=True)
    for p,records in totals.items():
        for row in summarize(records,{}):
            if row['method'] not in ('bias','joint','guard_image'):
                continue
            mode = row['profile']
            total,matches,emitted,error,hold = map(sum,zip(*receipts[p,mode]))
            row.update(condition=p,hold_s=HOLDS[mode],packets=total,matched=matches,emitted=emitted,
                       epoch_mae_ms=round(1000.*error/emitted,4) if emitted else '')
            if any(m not in FIXED for m in modes):
                row.update(mean_hold_ms=round(1000.*hold/emitted,4) if emitted else '')
            yield row


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--first',type=int,default=730000)
    parser.add_argument('--count',type=int,default=9)
    parser.add_argument('--modes',nargs='+',choices=HOLDS,default=FIXED)
    parser.add_argument('--profiles',nargs='+',choices=PROFILES,default=PROFILES)
    a = parser.parse_args()
    if len(set(a.modes))!=len(a.modes) or len(set(a.profiles))!=len(a.profiles):
        parser.error('duplicate timing policy or condition')
    if a.out.exists() or not 1<=a.count<=36:
        parser.error('use a fresh output file and 1 to 36 timing histories')
    rows = list(run(a.cache,a.first,a.count,a.modes,a.profiles))
    with a.out.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
