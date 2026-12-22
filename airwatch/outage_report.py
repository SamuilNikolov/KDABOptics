"""Measure post-outage decisions on equal 30 Hz scene windows after visual inference."""
import argparse

import numpy as np

from .paced_replay import lost
from .paced_report import load_run
from .score import table
from .weather_data import ROOT


def intervals():
    """First available exposure through the next scheduled outage or clip end."""
    starts = [i for i in range(540) if lost(i,'burst') and not lost(i-1,'burst')]
    for begin,end in zip(starts,starts[1:]+[540]):
        resume = next(i for i in range(begin,end) if not lost(i,'burst'))
        yield begin,resume,end


def timely(row):
    return row['decision']=='correct' and not row['late']


def recovery(samples,before):
    """Count through the fifth consecutive on-time answer, including its processing time."""
    if len(samples)<30:
        raise ValueError('incomplete one-second observation window')
    first = None
    prior = None
    run = longest = wrong = 0
    sustained = None
    within_1s = False
    for i,r in enumerate(samples):
        if i and r['frame']!=samples[i-1]['frame']+1:
            raise ValueError('missing exposure')
        if first is None and 'track' in r:
            first = i
        if timely(r):
            run = run+1 if r['track']==prior else 1
            if run==5 and sustained is None:
                sustained = round(i*1000/30+r['age_ms'],3)
                within_1s = i<30
        else:
            run = 0
        prior = r.get('track')
        wrong = wrong+1 if r['decision']=='wrong' else 0
        longest = max(longest,wrong)
    pre = before.get('track')
    post = samples[first]['track'] if first is not None else None
    counts = {d:sum(r['decision']==d for r in samples)
              for d in ('missed','abstained','correct','wrong','dropped')}
    if sum(counts.values())!=len(samples):
        raise ValueError('unknown decision')
    return dict(slots=len(samples),**counts,on_time_correct=sum(map(timely,samples)),
                timely_before=timely(before),pre_track=pre,post_track=post,
                same_track=pre==post if pre is not None and post is not None else None,
                first_located_ms=(round(first*1000/30+samples[first]['age_ms'],3)
                                  if first is not None else None),
                sustained_ms=sustained,within_1s=within_1s,
                wrong_first_1s=sum(r['decision']=='wrong' for r in samples[:30]),
                longest_wrong_frames=longest)


def summarize(events):
    if not events:
        raise ValueError('no events')
    result = dict(windows=len(events),was_timely=sum(r['timely_before'] for r in events),
                  pairs=sum(r['same_track'] is not None for r in events),
                  continuous=sum(r['same_track'] is True for r in events),
                  recovered_1s=sum(r['within_1s'] for r in events),
                  recovered_1s_after_timely=sum(r['within_1s'] and r['timely_before'] for r in events),
                  windows_wrong=sum(r['wrong']>0 for r in events),
                  longest_wrong_frames=max(r['longest_wrong_frames'] for r in events))
    for k in ('slots','missed','abstained','correct','wrong','dropped','on_time_correct','wrong_first_1s'):
        result[k] = sum(r[k] for r in events)
    for name in ('first_located','sustained'):
        values = [r[name+'_ms'] for r in events if r[name+'_ms'] is not None]
        result[name+'_n'] = len(values)
        for q in (50,95):
            result[f'{name}_ms{q}'] = round(float(np.percentile(values,q)),3) if values else None
    return result


def windows(trials):
    for key in sorted(trials):
        actor,phase,coat,pattern = key
        if pattern not in ('steady','burst'):
            continue
        samples = trials[key]
        if len(samples)!=540:
            raise ValueError('incomplete clip')
        for begin,resume,end in intervals():
            yield dict(actor=actor,phase=phase,coat=coat,pattern=pattern,resume=resume,
                       **recovery(samples[resume:end],samples[begin-1]))


def report(runs):
    details,totals = [],[]
    control,base = next(iter(runs.values()))
    for run,(params,trials) in runs.items():
        if (set(trials)!=set(base) or params['hashes']!=control['hashes']
                or not {'burst','steady'}<=set(params['patterns'])):
            raise ValueError('requires same model files and matched steady and burst clips')
        events = list(windows(trials))
        details.extend(dict(run=run,**e) for e in events)
        for actor in ['all']+sorted({e['actor'] for e in events}):
            for pattern in ('steady','burst'):
                use = [e for e in events if e['pattern']==pattern and actor in ('all',e['actor'])]
                totals.append(dict(run=run,actor=actor,pattern=pattern,**summarize(use)))
    return totals,details


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    if not all(n.isidentifier() for n in [a.name,*a.runs]) or len(set(a.runs))!=len(a.runs):
        p.error('use unique local run names')
    reference = {}
    totals,details = report({n:load_run(ROOT/n,reference) for n in a.runs})
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'summary.csv',totals)
    table(folder/'windows.csv',details)
    for r in totals:
        print(r['run'],r['actor'],r['pattern'],'within 1 s',r['recovered_1s'],'of',r['windows'],
              'wrong',r['wrong'],'longest',r['longest_wrong_frames'])


if __name__=='__main__':
    main()
