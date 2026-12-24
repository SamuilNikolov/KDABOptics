"""Paired short-window reanalysis using an independently estimated common change."""
import argparse
from collections import defaultdict
import csv
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from statistics import median

from flight import Fleet
from .freshness_trials import draw
from .gateway_fit import Sample,compare,contrasts
from .latency_bank import simulate,RULES
from .latency_study import summarize
from .peer_trials import CONDITIONS,groups,packets,schedule,votes

POLICIES = ('native','guard','profile','linked','persistent','interval','agreement','review')
SCENARIOS = dict(CONDITIONS,peer_forward=('fresh','ahead'),peer_small=('fresh','small'))


def reference(scene,name,trace):
    origin = float(scene[2][0]['t'])
    fixes = {float(scene[7][i])-origin:f for i,(f,_) in trace[1].items()}
    for v in votes(scene,name,trace):
        f = fixes[v.snapshot]
        yield Sample(name,v.snapshot,v.available,replace(f,t=f.t-origin,arrival=f.arrival-origin),v.linked)


def timed(track):
    result = {}
    for tick in range(1,17):
        rows = [r for r in track if r.available<=tick]
        result[tick] = (contrasts(rows) if rows and 0<=tick-rows[-1].snapshot<=2.75 else [])
    return result


def decide(target,tracks):
    # One inspection each second, independent of the true scenario boundary.
    accepted = {}
    previous = None
    for tick in range(1,17):
        terms = [v for k,t in tracks.items() if k!=target for v in t[tick]]
        if any(v.source==target for v in terms):
            raise ValueError('target present in peer panel')
        raw = compare(terms,tick)
        if raw and raw.kind in ('time','distance'):
            accepted.setdefault('profile',raw)
        opt = compare(terms,tick,require_links=2)
        if opt and opt.kind in ('time','distance'):
            accepted.setdefault('linked',opt)
            if (previous and previous.kind==opt.kind and abs(previous.boundary-opt.boundary)<=.75
                    and previous.lag_s*opt.lag_s>0 and abs(previous.lag_s-opt.lag_s)<.2):
                accepted.setdefault('persistent',opt)
        previous = opt
    return accepted


def retime(scene,trace,fit,interval=False):
    """Update only timestamp hypotheses. Negative lag means earlier observations were old."""
    origin = float(scene[2][0]['t'])
    output = {}
    if not fit or fit.kind!='time':
        return output
    for i,(f,states) in trace[1].items():
        stamp = float(scene[7][i])-origin
        if interval and fit.after<stamp<=fit.through:
            continue
        correction = max(0.,fit.lag_s) if stamp>=fit.boundary else max(0.,-fit.lag_s)
        output[i] = replace(f,t=f.t-correction),states
    return output


def flags(seq,rule):
    bit = 1<<RULES.index(rule)
    return next((r for r in seq if r[3]&bit),None)


def select(original,adjusted,mode,wait):
    """Score only first camera-supported alerts, with an embargo until peer evidence arrives."""
    selected = {}
    for s,seq in original.items():
        selected[str(s)] = []
        for method in ('bias','joint'):
            base = flags(seq,method)
            if mode=='guard':
                row = flags(seq,'guard_image' if method=='joint' else 'guard')
            elif mode=='native':
                row = base
            else:
                row = flags(adjusted[s],method)
            if not row:
                continue
            decision,early,identity,_,x = row
            if mode=='agreement':
                if not base or base[4][1]*x[1]<=0:
                    continue
                decision = max(decision,base[0])
                # Evaluation labels affect credit, never the decision.
                early = max(early,base[1])
                if base[2]!='verified':
                    identity = 'unknown'
            selected[str(s)].append([max(decision,wait),early,identity,1<<RULES.index(method),x])
    return selected


def alter(scene,seed,name,scenario):
    if scenario not in ('small','ahead'):
        return packets(scene,name,seed,scenario)
    start,raw,repeats = packets(scene,name,seed,'fresh')
    distance = 25 if scenario=='ahead' else -15
    result = {}
    for i,(fix,states) in raw.items():
        x = tuple(a+(b-a)*distance/25 for a,b in zip(fix.point,states[25]))
        result[i] = replace(fix,point=x),states
    return start,result,repeats


def cohort(names,folder,seed,fleet):
    scenes = {n:draw(n,seed,folder,fleet) for n in names}
    inputs,terms = {},{}
    for n,scene in scenes.items():
        for variant in ('shared','fresh','distance','individual','recovery','small','ahead'):
            trace = alter(scene,seed,n,variant)
            inputs[n,variant] = trace
            terms[n,variant] = timed(list(reference(scene,n,trace)))
    for target,scene in scenes.items():
        peers = sorted(set(names)-{target})
        if len(peers)<3:
            raise ValueError('expected at least three other aircraft')
        @lru_cache(maxsize=None)
        def simulate_once(variant,fit=None,interval=False):
            trace = inputs[target,variant]
            fixed = retime(scene,trace,fit,interval) if fit else trace[1]
            return simulate(scene,trace[0],fixed,trace[2])
        for condition,(variant,reference_type) in SCENARIOS.items():
            panel = {}
            for j,n in enumerate(peers):
                style = reference_type
                if style=='one_bad':
                    style = 'distance' if j==seed%len(peers) else 'shared'
                panel[n] = terms[n,style]
            evidence = decide(target,panel)
            start = inputs[target,variant][0]-scene[2][0]['t']
            original = simulate_once(variant)
            for mode in POLICIES:
                policy = ('linked' if mode in ('interval','agreement') else
                          'persistent' if mode=='review' else mode)
                fit = evidence.get(policy)
                fixed = {k:[] for k in original}
                wait = 0.
                if fit and fit.kind=='time':
                    fixed = simulate_once(variant,fit,mode=='interval')
                    wait = fit.available-start
                if mode=='review':
                    # One end-of-window opinion. Explicitly pay the extra wait.
                    use = 'agreement' if fit and fit.kind=='time' else 'guard'
                    rows = select(original,fixed,use,16.-start)
                else:
                    rows = select(original,fixed,mode,wait)
                record = dict(clip=target,seed=seed,profile=mode,rows=rows)
                yield condition,record,fit
        simulate_once.cache_clear()


def evaluate(folder,first,count):
    results = defaultdict(list)
    stats = defaultdict(list)
    fleet = Fleet()
    for seed in range(first,first+count):
        start,amount = schedule(seed)
        for names in groups():
            for condition,r,fit in cohort(names,folder,seed,fleet):
                results[condition].append(r)
                target,_ = SCENARIOS[condition]
                # Truth enters only in the audit, after all classifier decisions.
                age = {'shared':amount,'recovery':-amount}.get(target,0.)
                stats[condition,r['profile']].append((fit,start,age))
        print('Completed',seed,flush=True)
    for condition,records in results.items():
        for row in summarize(records,{}):
            if row['method'] not in ('bias','joint'):
                continue
            attempts = stats[condition,row['profile']]
            time = [(f,s,a) for f,s,a in attempts if f and f.kind=='time']
            delay = [f.available-s for f,s,a in time]
            error = [abs(f.lag_s-a)*1000 for f,s,a in time]
            row.update(condition=condition,as_time=len(time),
                       as_distance=sum(bool(f and f.kind=='distance') for f,_,_ in attempts),
                       early_clock=sum(d<0 for d in delay),
                       target_lag_mae_ms=round(sum(error)/len(error),3) if error else '',
                       clock_delay_p50=round(median(delay),4) if delay else '')
            yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('--first',type=int,default=650000)
    p.add_argument('--count',type=int,default=12)
    a = p.parse_args()
    if a.dest.exists() or not 1<=a.count<=64:
        p.error('use an unused output and 1 to 64 seeds')
    data = list(evaluate(a.folder,a.first,a.count))
    with a.dest.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
