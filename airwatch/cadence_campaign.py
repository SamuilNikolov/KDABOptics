"""Bounded asynchronous replay of single-aircraft discrepancies on frozen optical tracks."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from itertools import product
import json
import os
from pathlib import Path
import shutil
from time import perf_counter

import numpy as np

from flight import Fleet
from sitegeo import llh
from .displacement import LinkedOffsets
from .geometry import unit
from .integrity import Feed,Integrity,motion
from .integrity_inputs import inputs
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .track_audit import associate
from .weather_campaign import lock,publish
from .weather_fleet import verify_clock

RATES = (1,2,5,10)
CASES = ('clean','delay','noisy','side10','side25','up10','north25','east25','drift2','radial150',
         'silence','no_fix','loss_side25')
ONSET,END = 7.,16.


def utc():
    return datetime.now(timezone.utc)


def fingerprint():
    files = ['airwatch/'+k+'.py' for k in ('cadence_campaign','integrity','displacement','compare',
             'geometry','optical_velocity','track_audit','integrity_inputs')]
    files += ['flight.py','sitegeo.py','Data/circuits.json']
    files += [p.relative_to(PROJECT).as_posix() for p in sorted((PROJECT/'Data/Circuits').glob('*.bin'))]
    return {k:digest(PROJECT/k) for k in files}


def cache(folder):
    """Only the evaluator sees geometric projection labels. No image inference is repeated."""
    manifest = {}
    for weather,phase,scene,frames in inputs():
        rec,actor,truth = scene
        verify_clock(rec.scene,frames)
        _,links = associate(rec,actor,truth,frames)
        ref = {(r['frame'],r['track']):r['reference'] for r in links}
        start = frames[0]['t']
        selected = [f for f in frames if f['t']<start+END]
        optical = []
        targets = []
        for f,items in motion(selected):
            optical.append(dict(t=f['t'],observations=items))
            targets.append([ref[f['frame'],o['track']] for o in items])
        name = f'{weather}_{phase}_{actor}'
        obj = dict(actor=actor,weather=weather,phase=phase,eye=rec.lenses[0].eye.tolist(),
                   optical=optical,targets=targets,source=identifier(frames))
        path = folder/(name+'.json')
        if not path.exists():
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(obj,allow_nan=False,separators=(',',':')),encoding='utf8')
            publish(tmp,path)
        elif identifier(read(path))!=identifier(obj):
            raise ValueError('changed camera inputs')
        manifest[name] = digest(path)
        print('camera',name,flush=True)
    if len(manifest)!=24:
        raise ValueError('incomplete input collection')
    return manifest


def schedule(clips,repeats):
    for seed in range(repeats):
        for i,name in enumerate(sorted(clips)):
            for j in range(len(RATES)):
                yield seed,name,RATES[(j+i+seed)%len(RATES)]


def signals(fleet,clip,hz,seed):
    """Use a common jittered clock and stochastic path across all interventions in one block."""
    actor = clip['actor']
    t0 = clip['optical'][0]['t']
    rng = np.random.default_rng(seed)
    elapsed = (np.arange(int(END*hz))+.22+rng.uniform(-.065,.065,int(END*hz)))/hz
    stamps = t0+elapsed
    location = fleet.at(stamps)[actor][:,:3]
    delayed = fleet.at(stamps-.20)[actor][:,:3]
    ray = unit(location-np.asarray(clip['eye']))
    right = unit(np.cross(ray,[0.,0.,1.]))
    noise = rng.normal(0.,3.,location.shape)
    for i,dt in enumerate(np.diff(stamps),1):
        rho = .9**(dt/.2)
        noise[i] = rho*noise[i-1]+np.sqrt(1-rho*rho)*noise[i]
    return elapsed,stamps,location,delayed,ray,right,noise,rng.random(len(stamps))<.15


def make_feed(signals,case,sign):
    elapsed,stamps,position,delayed,ray,right,noise,dropped = signals
    active = elapsed>=ONSET
    error = np.zeros_like(position)
    if case=='delay':
        error = delayed-position
    elif case in ('side10','side25','loss_side25'):
        error = right*(10 if case=='side10' else 25)*sign
    elif case=='drift2':
        error = right*(2.*sign*(elapsed-ONSET))[:,None]
    elif case=='radial150':
        error = ray*(150*sign)
    elif case in ('east25','north25','up10'):
        error[:,('east25','north25','up10').index(case)] = sign*(10 if case=='up10' else 25)
    elif case not in ('clean','noisy','silence','no_fix'):
        raise ValueError(case)
    error[~active] = 0.
    # No clock noise or random shifts in the ideal control. Other cases share noise.
    coords = llh(position+error+(0. if case=='clean' else noise))
    feed = Feed()
    for i,(t,(x,y,h)) in enumerate(zip(stamps,coords,strict=True)):
        if case=='loss_side25' and dropped[i]:
            continue
        if case in ('silence','no_fix') and ONSET<=elapsed[i]<ONSET+4:
            if case=='no_fix':
                feed.add(dict(id='A',t=float(t),position_valid=False))
            continue
        feed.add(dict(id='A',t=float(t),lon=float(x),lat=float(y),h=float(h)))
    return feed,error


def trial(clip,signals,hz,setting,case,sign):
    feed,error = make_feed(signals,case,sign)
    controller = Integrity(setting)
    offsets = LinkedOffsets(3.,report_hz=setting)
    start = clip['optical'][0]['t']
    hits = {}
    count = Counter()
    estimates = []
    recent = False
    for f,truth in zip(clip['optical'],clip['targets'],strict=True):
        t = f['t']
        obs = f['observations']
        elapsed = t-start
        reports = feed.snapshot(t)
        checks = controller.step(t,obs,reports)
        offsets.update(t,obs,checks,reports)
        # Scoring begins here. The controller receives neither labels nor the reference position.
        for r,ref in zip(checks,truth,strict=True):
            if r['report_id']!='A':
                continue
            if ref!=clip['actor']:
                count['wrong_link' if ref else 'unverified_link'] += 1
                continue
            d = r.get('displacement',{})
            if elapsed<ONSET:
                if elapsed>=ONSET-1 and 'residual' in r:
                    recent = True
                if d.get('time_guarded'):
                    count['pre_alarm'] += 1
                continue
            age = elapsed-ONSET
            count['linked'] += 1
            if r['status']=='report_gap':
                hits.setdefault('gap_s',round(age,5))
            if 'residual' in r:
                count['matched_packets'] += 1
                if elapsed>=ONSET+4.:
                    hits.setdefault('recovery_s',round(age-4.,5))
            if 'time_score' not in d:
                continue
            count['usable'] += 1
            if d['time_guarded']:
                hits.setdefault('alert_s',round(age,5))
                if age>=4:
                    count['late_alarm'] += 1
            if d['correlation_adjusted']:
                hits.setdefault('uncorrected_s',round(age,5))
            if age>=5.:
                i = int(np.searchsorted(signals[1],r['packet_t']))
                projected = np.array([signals[5][i],np.cross(signals[5][i],signals[4][i])])@error[i]
                estimates.append(float(np.linalg.norm([d['mean_right_m'],d['mean_up_m']]-projected)))
    return dict(case=case,hz=hz,setting=setting,sign=sign,prior=recent,
                **{k:count[k] for k in ('pre_alarm','linked','matched_packets','usable','wrong_link',
                                       'unverified_link','late_alarm')},
                **{k:hits.get(k) for k in ('alert_s','uncorrected_s','gap_s','recovery_s')},
                error_m=round(float(np.median(estimates)),5) if estimates else None)


def run(folder,until,repeats):
    if not utc()<until or repeats<1 or repeats>100:
        raise ValueError('invalid bounds')
    folder.mkdir(exist_ok=True)
    with lock('cadence.lock'):
        plan_path = folder/'plan.json'
        code = fingerprint()
        if not plan_path.exists():
            clips = cache(folder)
            write_once(plan_path,dict(code=code,clips=clips,repeats=repeats,cases=CASES,rates=RATES))
        plan = read(plan_path)
        if code!=plan['code'] or repeats!=plan['repeats']:
            raise ValueError('changed campaign code or repeats, use a new destination')
        tag = identifier(plan)
        jobs = folder/'jobs'
        jobs.mkdir(exist_ok=True)
        fleet = Fleet()
        for j,(seed,name,hz) in enumerate(schedule(plan['clips'],repeats)):
            path = jobs/f'{j:05d}.json'
            key = dict(plan=tag,seed=seed,clip=name,hz=hz)
            if path.exists():
                saved = read(path)
                if saved['key']!=key or saved['hash']!=identifier(saved['rows']):
                    raise ValueError('changed result')
                continue
            if utc()>=until:
                print('Time limit',utc(),flush=True)
                return
            if shutil.disk_usage(folder).free<5*1024**3:
                raise RuntimeError('insufficient unused storage')
            source = folder/(name+'.json')
            if digest(source)!=plan['clips'][name]:
                raise ValueError('changed observations')
            clip = read(source)
            begin = perf_counter()
            rng = int(identifier([name,seed,hz,'cadence836'])[:12],16)
            state = signals(fleet,clip,hz,rng)
            rows = [trial(clip,state,hz,setting,case,(-1)**seed)
                    for setting in dict.fromkeys((hz,5)) for case in CASES]
            obj = dict(key=key,rows=rows,hash=identifier(rows),seconds=perf_counter()-begin,
                       utc=utc().isoformat(),pid=os.getpid())
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(obj,allow_nan=False),encoding='utf8')
            publish(tmp,path)
            print(obj['utc'],j,seed,name,hz,round(obj['seconds'],2),flush=True)
        print('Complete',utc(),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',required=True,type=datetime.fromisoformat)
    parser.add_argument('--repeats',type=int,default=12)
    args = parser.parse_args()
    run(args.folder,args.until,args.repeats)
