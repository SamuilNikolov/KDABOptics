"""Measure scene time to a sustained correct visual answer on matched development clips."""
import argparse
import csv
from collections import defaultdict
import math

from .recordings import MODELS,read
from .score import table
from .weather_data import ROOT
from .material_trials import AIRFRAMES,COATS,PASSES
from .secondary_delta import group


def timeline(samples,actor,minimum=5):
    """Each sample is (position in the replay, scene seconds, accepted type or empty)."""
    if not samples or minimum<1 or actor not in MODELS:
        raise ValueError('missing or invalid timeline input')
    start = samples[0][1]
    last_i = last_t = None
    previous = ''
    first = dict(answer=None,correct=None,sustained=None)
    runs = dict(correct=0,wrong=0,unanswered=0)
    counts = runs.copy()
    peak = runs.copy()
    longest_span = runs.copy()
    switches = adjacent_calls = 0
    for i,t,label in samples:
        if not math.isfinite(t) or label not in ('',*MODELS):
            raise ValueError('invalid time or label')
        if last_i is not None and (i<=last_i or t<=last_t):
            raise ValueError('expected strictly increasing exposure indices and times')
        continuous = last_i is not None and i==last_i+1 and t-last_t<=.1+1e-8
        if continuous and previous and label:
            switches += int(previous!=label)
            adjacent_calls += 1
        state = 'unanswered' if not label else 'correct' if label==actor else 'wrong'
        counts[state] += 1
        if not continuous or not runs[state]:
            runs = dict.fromkeys(runs,0)
            began = t
        runs[state] += 1
        peak[state] = max(peak[state],runs[state])
        longest_span[state] = max(longest_span[state],round(1000*(t-began),3))
        for key,condition in [('answer',bool(label)),('correct',label==actor),
                              ('sustained',runs['correct']>=minimum)]:
            if first[key] is None and condition:
                first[key] = round(1000*(t-start),3)
        last_i,last_t,previous = i,t,label
    return dict(visible=len(samples),**counts,adjacent_calls=adjacent_calls,switches=switches,
                **{'first_'+k+'_ms':v for k,v in first.items()},
                **{'longest_'+k+'_frames':v for k,v in peak.items()},
                **{'longest_'+k+'_span_ms':v for k,v in longest_span.items()})


def rows(folder,name):
    with (folder/name).open(encoding='utf8') as f:
        yield from csv.DictReader(f)


def detail(folder):
    summaries = {}
    for r in rows(folder,'summary.csv'):
        k = r['clip'].replace('/','_')
        if k in summaries or r['stride']!='1' or r['runway'] or '..' in k or '\\' in k:
            raise ValueError('expected unique full-rate visual-only clips')
        group(r['clip'])
        summaries[k] = r
    frames = defaultdict(dict)
    for r in rows(folder,'frames.csv'):
        k,i = r['clip'],int(r['frame'])
        if k not in summaries or i in frames[k]:
            raise ValueError('unknown or duplicate exposure')
        frames[k][i] = r['candidate'] if r['visual_identified']=='True' else ''
    for k,s in sorted(summaries.items()):
        samples = []
        clock = []
        for pos,r in enumerate(read(folder/(k+'.json'))):
            i,t = r['frame'],r['t']
            if i in frames[k]:
                samples.append((pos,t,frames[k].pop(i)))
                clock.append((i,t))
        d = timeline(samples,s['actor'])
        if (frames[k] or d['visible']!=int(s['frames']) or d['correct']!=int(s['visual_correct'])
                or d['correct']+d['wrong']!=int(s['visual_identified'])):
            raise ValueError('frame data and summary disagree')
        yield (group(s['clip']),s['clip'],s['actor'],''),clock,d


def stepped(folder):
    p = read(folder/'params.json')
    if not p['stepped'] or p['hz']!=30 or p['clock']!='grid':
        raise ValueError('expected a stepped 30 Hz replay')
    clips = defaultdict(list)
    for r in rows(folder,'ticks.csv'):
        if int(r['take'])!=p['take']:
            raise ValueError('mismatched paint pass')
        key = r['actor'],r['phase'],r['coat']
        clips[key].append((int(r['frame']),float(r['tick']),r['prediction']))
    if set(clips)!={(a,b,c) for a in AIRFRAMES for b in PASSES for c in COATS}:
        raise ValueError('expected 20 stepped recordings')
    for (actor,phase,coat),samples in sorted(clips.items()):
        yield ('paint',phase,actor,coat),[(p['take'],i,t) for i,t,_ in samples],timeline(samples,actor)


def compare(folders,paint=False):
    baseline = None
    for folder in folders:
        clocks = {}
        for key,clock,data in (stepped if paint else detail)(folder):
            clocks[key] = clock
            g,clip,actor,coat = key
            yield dict(run=folder.name,group=g,clip=clip,actor=actor,coat=coat,**data)
        if not clocks or (baseline is not None and clocks!=baseline):
            raise ValueError('missing or different visible exposures')
        baseline = clocks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    p.add_argument('--stepped',action='store_true')
    a = p.parse_args()
    if not all(x.isidentifier() for x in [a.name,*a.runs]):
        p.error('use local experiment identifiers')
    data = list(compare([ROOT/k for k in a.runs],a.stepped))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'timeline.csv',data)
    print(len(data),'per-clip results,',sum(r['first_sustained_ms'] is None for r in data),'never sustained')


if __name__=='__main__':
    main()
