"""When is the correct type available continuously across all five matched paint passes?"""
import argparse
import csv
from itertools import groupby,product
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]/'Results'/'Recognition'/'weather'
COATS = ('stock','white','blue','red','repeat')
ACTORS = ('DA42','DA62')


def continuity(labels,found,actor):
    if set(labels)!=set(COATS) or set(found)!=set(COATS) or actor not in ACTORS:
        raise ValueError('incomplete material comparison')
    n = len(labels['stock'])
    if not n or any(len(series[c])!=n for series in (labels,found) for c in COATS):
        raise ValueError('unequal sequence lengths')
    correct = []
    wrong = missed = controls = 0
    for i in range(n):
        if any(labels[c][i] and not found[c][i] for c in COATS):
            raise ValueError('decision without a detection')
        ok = all(labels[c][i]==actor for c in COATS)
        error = any(labels[c][i] not in ('',actor) for c in COATS)
        lost = not all(found[c][i] for c in COATS)
        correct.append(ok)
        wrong += int(error)
        missed += int(lost and not error)
        controls += int(all(labels[c][i]==actor for c in ('stock','repeat')))
    # Wrong answers take precedence over losses when multiple coats fail at one tick.
    result = dict(ticks=n,controls_correct=controls,all_correct=sum(correct),any_wrong=wrong,
                  any_missed_without_wrong=missed,abstention_only=n-sum(correct)-wrong-missed)
    runs = [(value,len(list(g))) for value,g in groupby(correct)]
    result['longest_correct'] = max((k for flag,k in runs if flag),default=0)
    result['longest_internal_gap'] = max((k for flag,k in runs[1:-1] if not flag),default=0)
    result['internal_gaps'] = sum(not flag for flag,_ in runs[1:-1])
    for window in (5,30):
        # Number of trailing windows ending on the current exposure. No lookahead.
        first = None
        count = pos = 0
        for flag,length in runs:
            if flag and length>=window:
                if first is None:
                    first = pos+window-1
                count += length-window+1
            pos += length
        result[f'first_{window}_ms'] = None if first is None else round(first*1000/30,3)
        result[f'complete_{window}'] = count
    return result


def rows(folder,filename):
    with (folder/filename).open(encoding='utf8',newline='') as f:
        yield from csv.DictReader(f)


def inspect(folder):
    params = json.loads((folder/'params.json').read_text(encoding='utf8'))
    if (not params['stepped'] or params['clock']!='grid' or params['hz']!=30 or params['edge']!=1920
            or params['normalize'] or set(params['actors'])!=set(ACTORS) or len(params['phases'])!=1):
        raise ValueError('expected one native Full HD 30 Hz Diamond maneuver')
    phase, = params['phases']
    if phase not in ('departure','landing'):
        raise ValueError('unexpected maneuver')
    clips = {(actor,c):[] for actor,c in product(ACTORS,COATS)}
    for r in rows(folder,'ticks.csv'):
        key = r['actor'],r['coat']
        if (key not in clips or r['phase']!=phase or int(r['take'])!=params['take'] or
                r['found'] not in ('True','False') or int(r['frame'])!=len(clips[key])):
            raise ValueError('inconsistent material exposure')
        t,scene = float(r['tick']),float(r['scene_s'])
        if not math.isfinite(t) or not math.isfinite(scene) or abs(t-scene)>1.1e-8:
            raise ValueError('inconsistent scene time')
        clips[key].append((t,r['found']=='True',r['prediction']))
    saved = list(rows(folder,'stability.csv'))
    if len(saved)!=2 or {r['actor'] for r in saved}!=set(ACTORS):
        raise ValueError('incomplete stability summary')
    for actor in ACTORS:
        times = [x[0] for x in clips[actor,'stock']]
        if len(times)!=540 or any(abs(t-times[0]-i/30)>1.1e-8 for i,t in enumerate(times)):
            raise ValueError('incomplete 30 Hz timeline')
        if any([x[0] for x in clips[actor,c]]!=times for c in COATS):
            raise ValueError('different paint clocks')
        labels = {c:[x[2] for x in clips[actor,c]] for c in COATS}
        seen = {c:[x[1] for x in clips[actor,c]] for c in COATS}
        metrics = continuity(labels,seen,actor)
        row, = [r for r in saved if r['actor']==actor]
        if (row['phase']!=phase or int(row['visible'])!=len(times) or
                int(row['all_correct'])!=metrics['all_correct'] or
                int(row['both_controls_correct'])!=metrics['controls_correct']):
            raise ValueError('saved and recomputed stability differ')
        signature = {k:v for k,v in params.items() if k not in ('name','segment','motion_scale')}
        yield (signature,times,seen),dict(run=folder.name,actor=actor,phase=phase,**metrics)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    args = p.parse_args()
    if not all(s.isidentifier() for s in [args.name,*args.runs]) or len(set(args.runs))!=len(args.runs):
        p.error('use unique local run names')
    out = ROOT/args.name
    data,reference = [],{}
    for run in args.runs:
        for key,row in inspect(ROOT/run):
            if reference.setdefault(row['actor'],key)!=key:
                raise ValueError('different settings, observations or clocks across runs')
            data.append(row)
    out.mkdir(exist_ok=False)
    with (out/'continuity.csv').open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


if __name__=='__main__':
    main()
