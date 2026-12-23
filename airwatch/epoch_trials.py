"""Paired KDAB receiver-clock replays, always one position opportunity per second."""
import argparse
from dataclasses import replace
import gzip
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from .epoch_shift import EpochMonitor,abrupt,candidate
from .freshness import Fix,triple
from .freshness_trials import SharedCamera,draw,paths,timeline,score,normalize,signature
from .sparse_boundary import BoundaryCheck

PROFILES = ('steady','cache','burst','async','drift','hidden','speed','rough','coarse')
SHIFTS = (0,25,-25,50,-50)
METHODS = ('blind','bounded','old_joint','sensitive','gls','strict','step','support','clock_guard',
           'refine','joint_guard')


def conditions(scene,name,seed):
    position,eye,frames,_,_,_,schedule,t,noise,timing,spike,drop,repeat,vnoise = scene
    rng = np.random.default_rng(int(signature(['epoch931',name,seed])[:16],16))
    idx = schedule[1]
    stamp = t[idx]
    start = float(frames[0]['t']+rng.uniform(5.5,8.5))
    active = stamp>=start
    bias = rng.uniform(-.055,.055)
    err = rng.normal(0.,.085,len(idx))
    for j in range(1,len(idx)):
        err[j] = .15*err[j-1]+np.sqrt(1.-.15**2)*err[j]
    # Error in the time represented by a position can have either sign.
    jitter = bias+err
    age = rng.uniform(.03,.16,len(idx))
    varying = rng.uniform(.02,.65,len(idx))
    change = rng.uniform(.32,.55)
    ramp = np.clip((stamp-start)/4.,0.,1.)
    async_lag = rng.uniform(.1,.4,len(idx))
    network = np.minimum(4.,.35*np.exp(.6*timing[idx])+.8*(spike[idx]<.1))
    for profile in PROFILES:
        cache = varying if profile in ('async','rough') else age.copy()
        if profile in ('cache','burst','hidden','speed','coarse'):
            cache += change*active
        if profile=='drift':
            cache += change*ramp
        # An unreported cache change keeps an old age field even as the true age increases.
        reported = age if profile=='hidden' else cache
        quantum = .5 if profile=='coarse' else .1
        source = np.round(reported/quantum)*quantum
        epoch = np.minimum(stamp,np.round(stamp-source,6))
        actual = stamp-cache-jitter
        point = position(actual)
        vel = (position(actual+.05)-position(actual-.05))/.1
        axis = normalize(vel)
        if profile=='async':
            vel = (position(actual-async_lag+.05)-position(actual-async_lag-.05))/.1
        if profile=='speed':
            vel += active[:,None]*axis*4.
        scale = 2. if profile=='rough' else 1.
        measured = point+scale*noise[idx]
        vel += scale*vnoise[idx]
        missing = drop[idx]<.15
        if profile=='burst':
            missing |= active & (stamp<start+2.)
        packets = {}
        for j,i in enumerate(idx):
            if missing[j]:
                continue
            fix = Fix(float(epoch[j]),float(stamp[j]+network[j]),triple(measured[j]),.6,triple(vel[j]))
            states = {s:triple(measured[j]+s*axis[j]*active[j]) for s in SHIFTS}
            packets[i] = (fix,states)
        yield profile,start,packets,repeat<.12


def decisions(scene,packets,repeats):
    camera = SharedCamera()
    inputs = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    agents = {s:(BoundaryCheck(),EpochMonitor()) for s in SHIFTS}
    result = {s:[] for s in SHIFTS}
    for now,i in timeline(scene,packets,repeats,1):
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        camera.cache.clear()
        f,states = packets[i]
        for s,(base,model) in agents.items():
            fix = replace(f,point=states[s])
            old = base.push(fix,camera,now)
            row = model.push(fix,camera,now)
            m = old['motion']
            h = row['change']
            joint = next((x for x in old['direction_checks'] if x['joint']),None)
            indications = {}
            if m and m['nominal_flag']:
                indications['blind'] = m['nominal_m']
            if m and m['flag']:
                indications['bounded'] = m['estimate_m']
            if joint:
                indications['old_joint'] = joint['signed_step_m']
            if h:
                for method,ok in [('sensitive',candidate(h,3.6)),('gls',row['candidate']),
                                  ('strict',candidate(h,5.1)),('step',row['abrupt_step']),
                                  ('support',row['camera_support']),
                                  ('joint_guard',row['camera_support'] and not h['clock_step_compatible']),
                                  ('clock_guard',row['abrupt_step'] and not h['clock_step_compatible'])]:
                    if ok:
                        indications[method] = h['estimate_m']
            result[s].append((float(scene[7][i]),indications,row))
    return result


def firsts(scene,start,rows):
    out = {}
    end = scene[2][0]['t']+16.
    for snapshot,flags,r in rows:
        if r['decision_s']>end:
            break
        for method,estimate in flags.items():
            if method in out:
                continue
            status = 'report'
            if method in ('support','old_joint','joint_guard'):
                # Use the previous study's full-segment track verification.
                event = dict(r,t=scene[2][0]['t']+7.,alert=True)
                status = score(scene,[event],'clean',0)['identity']
            out[method] = [round(r['decision_s']-start,6),round(estimate,6),int(snapshot<start),status]
    if 'step' in out:
        out['refine'] = out['step']
        initial = next(r for _,f,r in rows if 'step' in f)
        for snapshot,flags,r in rows:
            if r['decision_s']>min(end,initial['decision_s']+4.):
                break
            if (r['decision_s']>initial['decision_s'] and 'step' in flags and
                    r['change']['first_after_s']==initial['change']['first_after_s'] and
                    r['change']['after']>=5 and flags['step']*out['step'][1]>0):
                out['refine'] = [round(r['decision_s']-start,6),round(flags['step'],6),
                                 out['step'][2],'report']
                break
    return out


def run(folder,dest,seeds,profiles):
    fleet = Fleet()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in seeds:
            for name in paths():
                scene = draw(name,seed,folder,fleet)
                for p,start,packets,repeats in conditions(scene,name,seed):
                    if p not in profiles:
                        continue
                    records = decisions(scene,packets,repeats)
                    data = {s:firsts(scene,start,r) for s,r in records.items()}
                    row = dict(seed=seed,clip=name,profile=p,delivered=len(packets),
                               released=len(records[0]),observed=round(scene[2][0]['t']+16.-start,6),data=data)
                    stream.write(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n')
            print(seed,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--start',type=int,default=512)
    p.add_argument('--count',type=int,default=16)
    p.add_argument('--profiles',nargs='+',choices=PROFILES,default=list(PROFILES))
    args = p.parse_args()
    run(args.folder,args.out,range(args.start,args.start+args.count),args.profiles)
