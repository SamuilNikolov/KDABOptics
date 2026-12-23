"""Paired optical comparisons with independently delayed camera and report events."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from sitegeo import llh
from . import local_replay
from .cadence_campaign import ONSET,END,fingerprint,make_feed,signals
from .delivery_replay import arrivals
from .delivery_trial import trial
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


HZ = 5
PROFILES = ('prompt','bursty','slow')
HOLDS = (65,150,250,500,800)
CASES = ('noisy','delay','side10','side25','up10')
TICK = .01


def protocol(source,repeats):
    plan = read(source/'plan.json')
    if (len(plan['clips'])!=24 or plan['code']!=fingerprint()
            or not 2<=repeats<=plan['repeats'] or repeats%2):
        raise ValueError('incompatible source data or repeat count')
    files = ('delivery_campaign','delivery_trial','delivery_replay','arrival','local_replay',
             'step_replay','attribution','evidence','recordings','reserve_protocol','weather_campaign')
    code = {'airwatch/'+f+'.py':digest(PROJECT/'airwatch'/(f+'.py')) for f in files}
    return dict(source=identifier(plan),clips=plan['clips'],hz=HZ,holds=list(HOLDS),
                profiles=list(PROFILES),cases=list(CASES),tick_s=TICK,repeats=repeats,code=code)


def schedule(plan):
    for seed in range(plan['repeats']):
        for i,name in enumerate(sorted(plan['clips'])):
            for j in range(len(PROFILES)):
                yield dict(seed=seed,clip=name,profile=PROFILES[(j+seed+i)%len(PROFILES)])


def inputs(clip):
    frames = []
    labels = {}
    for f,truth in zip(clip['optical'],clip['targets'],strict=True):
        # Recompute the rolling speed on delivered observations only.
        obs = [{k:v for k,v in o.items() if k!='rate'} for o in f['observations']]
        frames.append(dict(t=f['t'],observations=obs))
        labels[f['t']] = {o['track']:ref for o,ref in zip(obs,truth,strict=True)}
    if len(frames)!=len(labels):
        raise ValueError('duplicate exposure')
    return frames,labels


def decoded(state,case,seed):
    feed,_ = make_feed(state,case,(-1)**seed)
    return [dict(id='A',t=t,lon=float(x),lat=float(y),h=float(z))
            for t,(x,y,z) in zip(feed.stamps['A'],llh(feed.points['A']),strict=True)]


def measure(fleet,clip,spec):
    frames,labels = inputs(clip)
    start = frames[0]['t']
    seed = spec['seed']
    noise = int(identifier([spec['clip'],seed,HZ,'cadence836'])[:12],16)
    state = signals(fleet,clip,HZ,noise)
    # Same transport draws across cases and budgets, distinct across clips.
    delay = int(identifier([spec['clip'],seed,'delivery841'])[:12],16)
    out = []
    for case in CASES:
        reports = decoded(state,case,seed)
        events = arrivals(frames,reports,spec['profile'],delay,TICK)
        for hold in HOLDS:
            row = trial(events,hold,HZ,start+ONSET,start+END,'A',clip['actor'],labels)
            out.append(dict(case=case,**row))
    return dict(frames=len(frames),reports=len(state[1]),rows=out)


def validate(spec,obj):
    rows = obj['rows']
    if (spec['profile'] not in PROFILES or obj['reports']!=HZ*END or not 1<=obj['frames']<=500
            or [(r['case'],r['hold_ms']) for r in rows]!=[(k,h) for k in CASES for h in HOLDS]):
        raise ValueError('incomplete delivery experiment')
    transport = {}
    for r in rows:
        hold = r['hold_ms']
        signature = tuple(r[k] for k in ('reports_released','frames_released','report_late',
                          'frame_late','report_reordered','frame_reordered','pre_alarm'))
        if transport.setdefault(hold,signature)!=signature:
            raise ValueError('different transport or prehistory across paired cases')
        if (min(signature)<0 or r['reports_released']+r['report_late']!=obj['reports']
                or r['frames_released']+r['frame_late']!=obj['frames']
                or not 0<=r['late_alarms']<=r['usable']<=r['reports_released']
                or r['frame_reordered']>r['frames_released']
                or r['report_reordered']>r['reports_released']):
            raise ValueError('invalid delivery counts')
        if hold!=HOLDS[0] and (r['reports_released']<previous['reports_released']
                               or r['frames_released']<previous['frames_released']):
            raise ValueError('inconsistent wait budgets')
        previous = r
        m,a = r['measurement_s'],r['alert_s']
        raw = r['raw_s']
        if (raw is not None and not 0<=raw<END-ONSET
                or raw is None and (r['unsupported'] or r['raw_in_time'])
                or (None if r['unsupported'] else raw)!=m
                or (r['raw_in_time'] and not r['unsupported'])!=(a is not None)):
            raise ValueError('invalid first response attribution')
        if m is not None and (not r['usable'] or not 0<=m<END-ONSET
                              or a is None and not r['late_alarms']):
            raise ValueError('inconsistent measurement time')
        if a is not None and (m is None or not 0<=a<END-ONSET
                              or not hold/1000.-1.e-7<=a-m<=hold/1000.+TICK+1.e-7):
            raise ValueError('invalid consumer time')


def run(source,folder,until,repeats):
    if source.resolve()==folder.resolve():
        raise ValueError('choose a separate output')
    plan = protocol(source,repeats)
    fleet = Fleet()

    def evaluate(spec):
        return measure(fleet,verified_clip(source,spec['clip']),spec)

    return local_replay.run(folder,until,plan,schedule(plan),evaluate,validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',required=True,type=datetime.fromisoformat)
    p.add_argument('--repeats',type=int,default=6)
    args = p.parse_args()
    run(args.source,args.folder,args.until,args.repeats)
