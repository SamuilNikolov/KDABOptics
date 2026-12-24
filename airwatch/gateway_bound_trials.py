"""Evaluate conditional displacement intervals and abstention on new 1 Hz histories."""
import argparse
from collections import defaultdict
import csv
from dataclasses import replace
from math import hypot
from pathlib import Path
from statistics import median

from flight import Fleet
from .epoch_shift import optical
from .freshness import Monitor
from .freshness_trials import SharedCamera,draw,score,timeline
from .gateway_bounds import Observation,POLICIES,bounds
from .gateway_async import asynchronous
from .gateway_fit import Sample
from .gateway_trials import decide,reference,timed
from .peer_trials import groups,packets
from .sparse_motion import unit,dot

SCENARIOS = {
    'all':('shared',1.,0.), 'half':('shared',.5,0.), 'none':('shared',0.,0.),
    'earlier':('shared',1.,-2.), 'later':('shared',1.,2.), 'recovery':('recovery',1.,0.)
}
SHIFTS = (0,-25,25,-50,50)


def observations(scene,name,trace,s,until):
    origin = float(scene[2][0]['t'])
    _,raw,repeats = trace
    camera = SharedCamera()
    frames = iter(sorted(scene[5],key=lambda x:x[0]))
    frame = next(frames,None)
    agent = Monitor(1)
    rows,labels = [],{}
    for now,i in timeline(scene,raw,repeats,1):
        if now-origin>until:
            break
        while frame and frame[0]<=now:
            camera.add(frame[1],frame[0])
            frame = next(frames,None)
        camera.cache.clear()
        f,states = raw[i]
        fix = replace(f,point=states[s])
        result = agent.push(fix,camera,now)
        stamp = float(scene[7][i])-origin
        key = agent.key if 'track' in result else None
        link = (key,agent.start) if key else None
        offset = optical(camera,key,fix) if key else None
        rate = None
        if offset is not None:
            line = unit([a-b for a,b in zip(fix.point,key[2])])
            if line:
                rate = hypot(*fix.speed)*sqrt_nonnegative(1.-dot(unit(fix.speed),line)**2)
                labels[stamp] = result
        t = replace(fix,t=fix.t-origin,arrival=fix.arrival-origin)
        rows.append(Observation(Sample(name,stamp,now-origin,t,bool(link)),link,offset,rate))
    return rows,labels


def sqrt_nonnegative(x):
    return max(0.,x)**.5


def verified(scene,history,stamps):
    if not stamps:
        return False
    # The final association audit covers all observations from its link start.
    event = dict(history[max(stamps)],t=scene[2][0]['t']+7.,alert=True)
    return score(scene,[event],'clean',0)['identity']=='verified'


def target(scene,name,trace,event,offset,compare=False):
    until = min(16.,event.available+2.) if event and event.kind=='time' else None
    answers,labels = {},{}
    for s in SHIFTS:
        if until is None:
            rows,history = [],{}
        else:
            rows,history = observations(scene,name,trace,s,until)
        labels[s] = history
        answers[s] = {k:bounds(rows,event,until,k) if until is not None else None for k in POLICIES}
        if compare:
            for k in POLICIES:
                answers[s]['async_'+k] = asynchronous(rows,event,until,k) if until is not None else None
            if compare=='strict':
                answers[s]['strict_unknown'] = (asynchronous(rows,event,until,'unknown',3.75)
                                                if until is not None else None)
    onset = trace[0]-scene[2][0]['t']+offset
    for s in SHIFTS[1:]:
        for policy in answers[s]:
            a = answers[s][policy]
            ctrl = answers[0][policy]
            eligible = bool(a and a.latest_snapshot>=onset)
            verified_image = bool(a and a.image_agrees and verified(scene,labels[s],a.evidence))
            for rule in ('motion','image'):
                image = rule=='image'
                false = bool(ctrl and (ctrl.image_agrees if image else ctrl.direction))
                raw = bool(a and (a.image_agrees if image else a.direction))
                sign = bool(raw and eligible and not false and s*a.direction>0 and
                            (not image or verified_image))
                yield dict(shift=s,policy=policy,rule=rule,clock=until is not None,
                           evaluated=eligible,covered=bool(eligible and a.low<=s<=a.high),
                           width=a.high-a.low if eligible else None,false=false,raw=raw,
                           identity_failed=bool(raw and image and not verified_image),
                           signed=sign,within5=bool(sign and abs(a.estimate-s)<=5.),
                           delay=until-onset if sign else None)


def cohort(names,seed,folder,fleet,compare=False):
    scenes = {n:draw(n,seed,folder,fleet) for n in names}
    for peer in ('shared','recovery'):
        inputs = {n:packets(scene,n,seed,peer) for n,scene in scenes.items()}
        tracks = {n:timed(list(reference(scene,n,inputs[n]))) for n,scene in scenes.items()}
        for name,scene in scenes.items():
            evidence = decide(name,tracks).get('linked')
            for key,(scenario,fraction,offset) in SCENARIOS.items():
                if scenario!=peer:
                    continue
                trace = packets(scene,name,seed,scenario,fraction=fraction,shift_offset=offset)
                for result in target(scene,name,trace,evidence,offset,compare):
                    yield key,result


def run(folder,first,count,compare=False):
    fleet = Fleet()
    stats = defaultdict(list)
    for seed in range(first,first+count):
        for names in groups():
            for condition,r in cohort(names,seed,folder,fleet,compare):
                stats[condition,r['policy'],r['rule'],r['shift']].append(r)
        print('Completed',seed,flush=True)
    for (p,mode,rule,s),rows in sorted(stats.items()):
        summary = dict(condition=p,policy=mode,rule=rule,shift=s,n=len(rows))
        for k in ('clock','evaluated','covered','false','raw','identity_failed','signed','within5'):
            summary[k] = sum(r[k] for r in rows)
        for k in ('width','delay'):
            values = [r[k] for r in rows if r[k] is not None]
            summary[k+'_p50'] = round(median(values),4) if values else ''
        yield summary


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--first',type=int,default=660000)
    p.add_argument('--count',type=int,default=16)
    p.add_argument('--compare',action='store_true')
    p.add_argument('--strict',action='store_true',help='add conservative two-boundary policy')
    args = p.parse_args()
    if not 1<=args.count<=64 or args.dest.exists():
        p.error('use a new file and 1 to 64 timing histories')
    records = list(run(args.folder,args.first,args.count,'strict' if args.strict else args.compare))
    with args.dest.open('x',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
