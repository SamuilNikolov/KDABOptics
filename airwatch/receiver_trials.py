"""Paired 1 Hz experiments with a separate receiver on the camera's local clock."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .epoch_bias import BiasMonitor
from .freshness_trials import draw,SharedCamera,signature,score,timeline
from .late_trials import design,OFFSETS
from .receiver_clock import dispatch,POLICIES,INGRESS
from .sequence_data import names

CASES = ('stable','step','recovery','backward','forward','shared','queue','remote',
         'noise','foreign','loss','burst')
SHIFTS = (0,25,-25)
ADDITIONAL = ('prequeue','ingress_jump','missing_ingress','double_fault')


def variants(scene,name,seed,profiles=CASES):
    """The side path starts at the physical receiver update, before API polling."""
    rng = np.random.default_rng(int(signature(['local',seed,name])[:16],16))
    n = len(scene[7])
    dt = rng.lognormal(np.log(.012),.45,n)
    remote = rng.lognormal(np.log(.16),.62,n)+.5*(rng.random(n)<.12)
    phase = rng.uniform(-.008,.008)
    tag_noise = rng.normal(size=n)
    drop = rng.random(n)
    wrong = rng.random(n)<.12
    jump = rng.uniform(.2,.55)
    foreign = rng.choice([-1.,1.],n)*rng.uniform(.16,.55,n)
    wire = rng.lognormal(np.log(.003),.35,n)
    missing = rng.random(n)<.25
    for base,onset,_,packets,truth,events in design(scene,name,seed):
        if base not in ('stable','step','recovery'):
            continue
        switch = onset-OFFSETS[(seed//3)%3]
        main = [item for item in events if item[1]==1]
        for case in profiles:
            origin = 'stable' if case in ('stable','backward','forward') else (
                'recovery' if case=='recovery' else 'step')
            if origin!=base:
                continue
            both = list(main)
            for i,epoch in truth.items():
                t = scene[7][i]
                if drop[i]<(.55 if case=='loss' else .15):
                    continue
                if case=='burst' and -1.<=t-switch<2.:
                    continue
                active = t>=switch
                capture = epoch
                latency = dt[i]
                if case=='shared' and active:
                    # A common upstream cache suppresses evidence of its age on both paths.
                    capture = max(epoch,packets[i][0].t)
                if case=='foreign' and wrong[i]:
                    capture += foreign[i]
                if case=='remote':
                    latency = remote[i]
                if case in ('queue','prequeue','double_fault') and active:
                    latency += jump
                stamp = capture+phase+tag_noise[i]*(.075 if case=='noise' else .008)
                if active and case in ('backward','forward'):
                    stamp += jump*(1. if case=='forward' else -1.)
                if case=='double_fault' and active:
                    stamp += jump
                ingress = capture+min(wire[i],.8*latency)
                if case=='remote':
                    ingress = capture+.95*latency
                if case=='prequeue' and active:
                    ingress += jump
                if case=='ingress_jump' and active:
                    ingress -= jump
                value = None if case=='missing_ingress' and missing[i] else float(ingress)
                both.append((float(capture+latency),0,(str(i),float(stamp),value)))
            yield case,onset,packets,truth,sorted(both,key=lambda e:e[:2])


def retime(events,policy,base,truth,end,delay=.012,tolerance=.080):
    releases,counts = dispatch(events,policy,delay,tolerance)
    data = {}
    errors,wait = [],[]
    matched = 0
    for item in releases:
        if item.epoch is None or item.released>end:
            continue
        i = int(item.report.key)
        f,states = base[i]
        data[i] = replace(f,t=item.epoch,arrival=item.released),states
        errors.append(abs(item.epoch-truth[i]))
        wait.append(item.released-item.report.arrival)
        matched += int(item.matched)
    return data,dict(packets=len(base),used=len(data),matched=matched,withheld=counts['withheld'],
                     error=sum(errors),wait=sum(wait))


def observe(scene,onset,data,shifts=SHIFTS):
    frame_start = scene[2][0]['t']
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda v:v[0]))
    frame = next(frames,None)
    monitors = {s:BiasMonitor() for s in shifts}
    out = {s:[] for s in shifts}
    for now,i in timeline(scene,data,np.zeros(len(scene[7]),bool),1):
        if now>frame_start+16.:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        f,points = data[i]
        for s,m in monitors.items():
            event = m.push(replace(f,point=points[s]),camera,now)
            if not event['bias_checked']:
                continue
            x = event['change']
            camera_ok = bool(event['image_checked'])
            verified = False
            if camera_ok:
                test = dict(event,t=frame_start+7.,alert=True)
                verified = score(scene,[test],'clean',0)['identity']=='verified'
            out[s].append([round(now-onset,6),bool(scene[7][i]<onset),camera_ok,verified,
                           round(x['estimate_m'],5),round(x['sigma_m'],5),bool(event['guarded'])])
    return out


def sample(scene,name,seed,profiles=CASES,policies=POLICIES):
    cache = {}
    end = scene[2][0]['t']+16.
    for case,onset,base,truth,events in variants(scene,name,seed,profiles):
        for policy in policies:
            data,stats = retime(events,policy,base,truth,end)
            key = tuple((i,f,tuple(states[s] for s in SHIFTS)) for i,(f,states) in data.items())
            if key not in cache:
                cache[key] = observe(scene,onset,data)
            yield dict(clip=name,seed=seed,case=case,policy=policy,stats=stats,rows=cache[key])


def write(folder,cache,start,count,profiles,policies):
    folder.mkdir(parents=True,exist_ok=True)
    spec = json.dumps([start,count,profiles,policies],separators=(',',':'))
    design_file = folder/'study.json'
    if design_file.exists():
        if design_file.read_text()!=spec:
            raise ValueError('different experiment, choose a fresh folder')
    else:
        design_file.write_text(spec)
    fleet = Fleet()
    for seed in range(start,start+count):
        dest = folder/f'{seed}.gz'
        if dest.exists():
            continue
        temp = dest.with_suffix('.part')
        with gzip.open(temp,'wt',compresslevel=2,encoding='utf8') as f:
            for name in names('test'):
                scene = draw(name,seed,cache,fleet)
                for rec in sample(scene,name,seed,profiles,policies):
                    f.write(json.dumps(rec,allow_nan=False,separators=(',',':'))+'\n')
        temp.rename(dest)
        print(seed,flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cache',type=Path)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--start',type=int,default=771000)
    cli.add_argument('--count',type=int,default=18)
    cli.add_argument('--cases',nargs='+',choices=CASES+ADDITIONAL,default=CASES)
    cli.add_argument('--policies',nargs='+',choices=POLICIES+INGRESS,default=POLICIES)
    args = cli.parse_args()
    if (args.count<=0 or args.count%9 or len(set(args.cases))!=len(args.cases) or
            len(set(args.policies))!=len(args.policies) or 'declared' not in args.policies):
        cli.error('include declared, a positive multiple of nine seeds and unique methods and cases')
    write(args.folder,args.cache,args.start,args.count,args.cases,args.policies)
