"""Matched replay of actual along-track and camera-plane displacements at 1 Hz."""
import argparse
from dataclasses import replace
import gzip
import json
from math import hypot
from pathlib import Path

import numpy as np

from flight import Fleet
from .freshness import Camera, Fix, triple
from .freshness_trials import draw, paths, normalize, timeline, score, ONSET, signature
from .sparse_motion import SparseMotion,ReferenceClock

# (age mode, allowed width, independently timed, noise multiplier, outage)
PROFILES = {
    'fresh': ('fresh',.6,False,1,False),
    'late': ('late',.6,False,1,False),
    'outage': ('late',.6,False,1,True),
    'jitter': ('jitter',.6,False,1,False),
    'late250': ('late',.25,True,1,False),
    'late100': ('late',.1,True,1,False),
    'late050': ('late',.05,True,1,False),
    'speed_bias': ('late',.1,True,1,False),
    'jitter100': ('jitter',.1,True,1,False),
    'outside': ('outside',.6,False,1,False),
    'wide': ('outside',1.5,False,1,False),
    'wrong100': ('late',.1,False,1,False),
    'noisy100': ('jitter',.1,True,2,False),
    'private': ('late',.6,False,1,False),
    'one_bad': ('late',.6,False,1,False),
}
CASES = ('clean','side25','forward25','back25','forward50','back50')
FIELDS = ('right_up_m','paired_right_up_m','center_right_up_m','refined_right_up_m')


def histories(scene,name,seed):
    pos,eye,frames,_,_,_,schedule,stamp,noise,timing,spike,drop,repeat,vnoise = scene
    active = stamp-frames[0]['t']>=ONSET
    jitter = np.random.default_rng(int(signature(['928',name,seed])[:16],16)).uniform(0,.6,len(stamp))
    delay = np.minimum(4.,.35*np.exp(.6*timing)+.8*(spike<.10))
    for age_mode,lag in [('fresh',0.),('late',.5*active),('jitter',jitter),('outside',1.4*active)]:
        actual = stamp-lag
        x = pos(actual)
        v = (pos(actual+.05)-pos(actual-.05))/.1
        side = normalize(np.cross(normalize(x-eye),[0.,0.,1.]))
        along = normalize(v)
        sign = (-1)**seed
        offsets = dict(clean=np.zeros_like(x),side25=sign*25*side,forward25=25*along,
                       back25=-25*along,forward50=50*along,back50=-50*along)
        for profile,(mode,width,timed,mult,outage) in PROFILES.items():
            if mode!=age_mode:
                continue
            # Independent source timestamp bucket. The receiver knows the
            # upper edge and its width only. Arrival always uses snapshot time.
            upper = np.minimum(stamp,np.ceil(actual/width)*width) if timed else stamp
            packets = {}
            for i in schedule[1]:
                if drop[i]<.15 or (outage and active[i] and stamp[i]-frames[0]['t']<ONSET+2.):
                    continue
                state = x[i]+mult*noise[i]
                bias = 4.*along[i] if profile=='speed_bias' and active[i] else 0.
                f = Fix(float(upper[i]),float(stamp[i]+delay[i]),triple(state),width,triple(v[i]+mult*vnoise[i]+bias))
                packets[i] = (f,{k:triple(state+active[i]*delta[i]) for k,delta in offsets.items()})
            shared = None if timed else witnesses(scene,name,seed,lag,profile)
            yield profile,packets,repeat<.12,shared


def witnesses(scene,name,seed,lag,profile):
    rng = np.random.default_rng(int(signature(['reference',name,seed])[:16],16))
    idx = scene[6][1]
    t = scene[7][idx]
    age = np.broadcast_to(lag,scene[7].shape)[idx]
    if profile=='private':
        age = np.zeros_like(t)
    events = []
    for j in range(9):
        speed = 40.+5*j
        drift = rng.uniform(-.025,.025,len(idx))
        hidden = np.maximum(age+drift,0.)
        x = speed*(t-t[0]-hidden)+rng.normal(0,3.,len(idx))
        if profile=='one_bad' and j==0:
            x += 80.*(age>0.)
        vel = speed+rng.normal(0,.45,len(idx))
        delay = .35*np.exp(.6*rng.normal(size=len(idx)))+.8*(rng.random(len(idx))<.1)
        lost = rng.random(len(idx))<.15
        for i in np.where(~lost)[0]:
            fix = Fix(float(t[i]),float(t[i]+delay[i]),(float(x[i]),1000.,0.),.6,(float(vel[i]),0.,0.))
            events.append((fix.arrival,str(j),fix))
    return sorted(events,key=lambda x:x[0])


def replay(scene,packets,repeats,shared=None):
    clock = ReferenceClock('A',list(map(str,range(9)))) if shared else None
    refs = iter(shared or ())
    ref = next(refs,None)
    monitors = {k:SparseMotion(references=clock) for k in CASES}
    rows = {k:[] for k in CASES}
    camera = Camera()
    inputs = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(inputs,None)
    for now,i in timeline(scene,packets,repeats,1):
        while ref and ref[0]<=now:
            clock.add(ref[1],ref[2])
            ref = next(refs,None)
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(inputs,None)
        fix,states = packets[i]
        for k,m in monitors.items():
            row = m.push(replace(fix,point=states[k]),camera,now)
            # Snapshot time is used only for scoring after the decision.
            rows[k].append(dict(row,t=float(scene[7][i])))
    return rows


def inspect(scene,case,events,seed):
    start = scene[2][0]['t']+ONSET
    valid = [r for r in events if r['decision_s']<=start+9.]
    result = score(scene,valid,case,seed)
    record = dict(early=result['early'],identity=result['identity'],first=result['first_s'])
    alerts = [r for r in valid if r['t']>=start and r['alert']]
    if alerts and case=='side25':
        head = alerts[0]
        def error(r,key):
            a,b = r[key]
            return round(hypot(a-(-1)**seed*25,b),5)
        record['errors'] = [error(head,k) for k in FIELDS]
        record['depth'] = head['uses_depth_assumption']
        # At most one refinement, from the same uninterrupted link and
        # the same indication run. Score every contributing identity again.
        for r in alerts[1:]:
            if (r['link_start_s']!=head['link_start_s'] or r['rolling_count']<=2
                    or r['decision_s']>head['decision_s']+4.):
                break
            if r['rolling_count']==4:
                extra = score(scene,[r],case,seed)
                if extra['identity']=='verified':
                    record['refit'] = [error(r,'rolling_right_up_m'),extra['first_s']]
                break
    record['opportunities'] = sum(bool(r['motion']) and r['t']>=start for r in valid)
    record['shared_opportunities'] = sum(bool(r.get('shared_cache_hypothesis')) and r['t']>=start for r in valid)
    first = next((r for r in valid if r.get('shared_cache_hypothesis') and r['shared_cache_hypothesis']['flag']),None)
    if first:
        record['shared'] = [round(first['decision_s']-start,5),
                            round(first['shared_cache_hypothesis']['estimate_m'],5),int(first['t']<start)]
    first = next((r for r in valid if r['motion'] and r['motion']['flag'] and
                  min(abs(x) for x in r['motion']['timing_interval_m'])>r['motion']['limit_m']+11.),None)
    if first:
        record['strict'] = [round(first['decision_s']-start,5),
                            round(first['motion']['estimate_m'],5),int(first['t']<start)]
    for key,flag,estimate in [('blind','nominal_flag','nominal_m'),('bounded','flag','estimate_m')]:
        first = next((r for r in valid if r['motion'] and r['motion'][flag]),None)
        if first:
            motion = first['motion']
            record[key] = [round(first['decision_s']-start,5),round(motion[estimate],5),
                           int(first['t']<start),*[round(x,5) for x in motion['timing_interval_m']]]
    return record


def run(folder,dest,seeds,profiles):
    if dest.exists():
        raise FileExistsError(dest)
    fleet = Fleet()
    names = paths()
    with gzip.open(dest,'xt',encoding='utf8',newline='\n') as stream:
        for seed in seeds:
            for name in names:
                scene = draw(name,seed,folder,fleet)
                for p,packets,repeats,shared in histories(scene,name,seed):
                    if p not in profiles:
                        continue
                    rows = replay(scene,packets,repeats,shared)
                    data = {c:inspect(scene,c,r,seed) for c,r in rows.items()}
                    record = dict(seed=seed,clip=name,profile=p,results=data)
                    stream.write(json.dumps(record,allow_nan=False,separators=(',',':'))+'\n')
            print('Completed seed',seed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--repeat',type=int,default=8)
    parser.add_argument('--start',type=int,default=128)
    parser.add_argument('--profiles',nargs='+',choices=PROFILES,default=list(PROFILES))
    a = parser.parse_args()
    run(a.folder,a.dest,range(a.start,a.start+a.repeat),a.profiles)
