"""Aggregate campaigns without counting the same trajectory as independent flights."""
from datetime import datetime,timezone
import csv
import json
import re
import numpy as np

from .score import table
from .weather_data import ROOT
from .recordings import read, MODELS

MANUAL = ('BasicFull','TimedCorrected')
PREFIX = ('Baseline_basic','Baseline_sensitive','Baseline_persistent','FirstWeather',*MANUAL,
          'Detection','Joint','NoAugDetect','NoAugJoint','StandardJoint','BalancedJoint',
          'UnpairedJoint','WideJoint','SensitiveJoint','BasicJoint','FullRate','FullTransfer','Transfer')


def summarize(data,identity):
    n = sum(int(d['frames']) for d in data)
    correct = sum(int(d[identity+'correct']) for d in data)
    answered = sum(int(d[identity+'identified']) for d in data)
    hits = sum(int(d['found']) for d in data)
    return dict(n=n,found=hits,answered=answered,correct=correct,
                detection=hits/n,coverage=answered/n,precision=correct/answered if answered else None,
                end_to_end=correct/n,wrong=(answered-correct)/n)


def interval(rows,field):
    # The paired unit here is the model and maneuver combination, never the frame.
    # Report only descriptive uncertainty on a tiny fixed synthetic design.
    x = np.asarray([r[field] for r in rows],float)
    rng = np.random.default_rng(724)
    resampled = x[rng.integers(len(x),size=(4000,len(x)))].mean(1)
    return tuple(float(a) for a in np.percentile(resampled,[2.5,97.5]))


def aggregate(job):
    name = job['name']
    label = re.sub('[0-9]+$','',name)
    if label not in PREFIX:
        return []
    path = ROOT/name/'summary.csv'
    if not path.is_file():
        return []
    with path.open(encoding='utf8') as f:
        clips = list(csv.DictReader(f))
    if len(clips)!=10 or len(set(r['clip'] for r in clips))!=10:
        raise ValueError('expected ten distinct evaluation clips '+name)
    groups = {r['clip'].split('_')[0] for r in clips}
    if 'Reserve' in name or any('Reserve' in r['clip'] for r in clips):
        raise ValueError('do not include sealed results')
    if len(groups)!=1 and groups!={'M4','M6'}:
        raise ValueError('unexpected mixture of flight sets')
    out = []
    for subset in ('all','DA42','DA62','diamonds','jets','C172P'):
        match = {'all':{r['actor'] for r in clips},'diamonds':{'DA42','DA62'},'jets':{'B739','A320neo'}}
        use = [r for r in clips if r['actor'] in match.get(subset,{subset})]
        for constraint,prefix in [('visual','visual_'),('veto','')]:
            scores = summarize(use,prefix)
            by_clip = [summarize([r],prefix) for r in use]
            low,high = interval(by_clip,'end_to_end')
            out.append(dict(name=name,variant=label,subset=subset,condition=constraint,
                            dataset='transfer' if groups=={'M4','M6'} else 'heavy',
                            stride=use[0].get('stride',''),**scores,
                            macro=float(np.mean([a['end_to_end'] for a in by_clip])),
                            descriptive_low=low,descriptive_high=high,
                            worst_clip_ms95=max(float(r['ms95']) for r in use)))
    return out


def confusion(name):
    path = ROOT/name
    with (path/'summary.csv').open(encoding='utf8') as f:
        summary = {row['clip'].replace('/','_'):row for row in csv.DictReader(f)}
    counts = {key:dict(missed=0,abstain=0,**dict.fromkeys(MODELS,0)) for key in summary}
    with (path/'frames.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            # A runway veto can suppress an answer but never change the visual winner.
            label = ('missed' if row['found']!='True' else
                     row['candidate'] if row['visual_identified']=='True' else 'abstain')
            counts[row['clip']][label] += 1
    for key,row in summary.items():
        n = counts[key]
        if sum(n.values())!=int(row['frames']) or n[row['actor']]!=int(row['visual_correct']):
            raise ValueError('inconsistent frame and summary data '+key)
        yield dict(name=name,clip=row['clip'],actor=row['actor'],frames=row['frames'],**n)


def report():
    logs = ROOT/'jobs'
    runs = [read(p) for p in sorted(logs.glob('*.json')) if p.stem!='status']
    results = []
    stress = []
    matrix = []
    manual = [dict(name=k,args=['score']) for k in MANUAL if (ROOT/k/'frames.csv').is_file()]
    for r in runs+manual:
        scores = aggregate(r)
        if scores:
            matrix.extend(confusion(r['name']))
            results.extend(scores)
        if r['args'][0]=='weather_eval':
            for scenario,(n,answered,correct,paired,switched,changed) in r['metrics'].items():
                stress.append(dict(name=r['name'],scenario=scenario,n=n,answered=answered,correct=correct,
                                   paired=paired,switches=switched,changed=changed,coverage=answered/n,
                                   paired_rate=paired/n,switch_rate=switched/paired if paired else None))
    if results:
        table(ROOT/'per_run.csv',results)
        table(ROOT/'confusion.csv',matrix)
    if stress:
        table(ROOT/'paint_summary.csv',stress)
    status = read(logs/'status.json')
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    lines = ['# Local weather experiment log','',f'Updated {stamp}. {len(runs)} completed steps.',
             '',f"Latest worker event was {status['stage']} for {status.get('name','the campaign')} at {status['t']}.",
             '', '### Heavy rain development clips','',
             'Visual decisions before the runway size check. Reported values pool exposures within each run. '
             'Repeated seeds use exactly the same ten clips. Count both wrong decisions and missed decisions.',
             '', '| Run | Stride | Detected | Answered | Correct across all frames | Wrong across all frames | DA42 correct | DA62 correct | Slowest clip p95 |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for r in results:
        if (r['dataset'],r['subset'],r['condition'])!=('heavy','all','visual'):
            continue
        sub = {s['subset']:s for s in results if s['name']==r['name'] and s['condition']=='visual'}
        lines.append(f"| {r['name']} | {r['stride']} | {r['detection']:.1%} | {r['coverage']:.1%} | "
                     f"{r['end_to_end']:.1%} | {r['wrong']:.1%} | {sub['DA42']['end_to_end']:.1%} | "
                     f"{sub['DA62']['end_to_end']:.1%} | {r['worst_clip_ms95']:.1f} ms |")
    lines += ['','### Diamond type decisions at full rate','',
              'Each row counts visible frames. A miss has no matched track. An abstention has a track without a type decision.',
              '', '| Run | Clip | Visible | Missed | Abstained | Called DA42 | Called DA62 | Other type |',
              '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    full = {s['name'] for s in results if s['stride']=='1' and s['dataset']=='heavy'}
    for r in matrix:
        if r['name'] in full and r['actor'] in ('DA42','DA62'):
            other = sum(r[k] for k in ('C172P','A320neo','B739'))
            lines.append(f"| {r['name']} | {r['clip'].split('/')[-1]} | {r['frames']} | {r['missed']} | "
                         f"{r['abstain']} | {r['DA42']} | {r['DA62']} | {other} |")
    lines += ['','### Paint changes on fixed crops','',
              'A switch counts only where both versions gave an answer. Watch coverage and abstentions.',
              '', '| Run | Treatment | Correct | Answers | Paired | Label switches | Changes in acceptance |',
              '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for r in stress:
        lines.append(f"| {r['name']} | {r['scenario']} | {r['correct']}/{r['n']} | {r['answered']} | "
                     f"{r['paired']} | {r['switches']} | {r['changed']} |")
    lines += ['','These are synthetic data. Timings are vision compute on the current laptop under varying load. '
              'Use an isolated full-rate comparison before selecting a candidate.']
    (ROOT/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print('Jobs',len(runs),'summary rows',len(results),'paint rows',len(stress))


if __name__=='__main__':
    report()
