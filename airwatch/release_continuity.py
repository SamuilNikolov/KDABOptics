"""Timing of usable optical types on each continuous development track opportunity."""
import argparse
from collections import Counter,defaultdict
from math import isfinite
from statistics import median

from .decision_timeline import timeline,rows
from .development_pair import bind
from .recordings import STORE,read
from .reserve_audit import completed_clips,ARMS
from .reserve_protocol import identifier,digest
from .score import table
from .weather_fleet import measure
from .weather_data import ROOT


def episodes(samples):
    """Rows use replay order after held frames were removed. Never bridge a projection loss."""
    window = []
    for sample in samples:
        order,t,_,_ = sample
        if not isfinite(t):
            raise ValueError('invalid clock')
        if window:
            prev,stamp,_,_ = window[-1]
            if order<=prev or t<=stamp:
                raise ValueError('unordered observations')
            if order!=prev+1 or t-stamp>.1+1e-8:
                yield window
                window = []
        window.append(sample)
    if window:
        yield window


def measure_episode(samples,actor):
    if not samples or len(list(episodes(samples)))!=1:
        raise ValueError('expected a continuous projection')
    states = Counter()
    calls = []
    labels = []
    for i,t,state,label in samples:
        expected = 'correct' if actor==label else 'wrong' if label else None
        if (state not in ('miss','abstain','correct','wrong')
                or (state if state in ('correct','wrong') else None)!=expected):
            raise ValueError('inconsistent type outcome')
        states[state]+=1
        if state=='correct':
            calls.append((i,t))
        labels.append((i,t,label or ''))
    stats = timeline(labels,actor)
    gaps = [b-a for (i,a),(j,b) in zip(calls,calls[1:]) if j>i+1]
    elapsed = samples[-1][1]-samples[0][1]
    return dict(**stats,missed=states['miss'],withheld=states['abstain'],
                start_s=samples[0][1],end_s=samples[-1][1],span_ms=round(1000*elapsed,3),
                interruptions=len(gaps),longest_recovery_ms=round(1000*max(gaps),3) if gaps else None,
                tail_ms=round(1000*(samples[-1][1]-calls[-1][1]),3) if calls else None)


def gap_rows(samples,actor,observed):
    """Summarize outages bounded by correct answers inside one projection interval."""
    hits = [j for j,r in enumerate(samples) if r[2]=='correct']
    for a,b in zip(hits,hits[1:]):
        if b==a+1:
            continue
        middle = samples[a+1:b]
        counts = Counter(r[2] for r in middle)
        tracks,leads,gaps = set(),Counter(),[]
        for order,_,state,_ in middle:
            if state=='miss':
                continue
            item = observed[order,actor]
            tracks.add(item['track'])
            scores = item['model_scores']
            leader = item['candidate']
            if (not all(isfinite(v) and 0<=v<=1 for v in scores.values()) or
                    (leader and scores.get(leader)!=max(scores.values()))):
                raise ValueError('invalid candidate scores')
            leads['unavailable' if not leader else 'right' if leader==actor else 'wrong']+=1
            if actor in ('DA42','DA62'):
                other = 'DA62' if actor=='DA42' else 'DA42'
                gaps.append(scores[actor]-scores[other])
        yield dict(start_order=middle[0][0],end_order=middle[-1][0],
                   recovery_ms=round(1000*(samples[b][1]-samples[a][1]),3),
                   frames=b-a-1,missed=counts['miss'],withheld=counts['abstain'],wrong=counts['wrong'],
                   tracks=len(tracks),leader_right=leads['right'],leader_wrong=leads['wrong'],
                   no_leader=leads['unavailable'],
                   diamond_margin_median=round(median(gaps),6) if gaps else None)


def trace(scene,frames):
    links = []
    _,values = measure(scene,frames,links_out=links)
    labels = {(r['frame'],r['reference']):r['visual'] for r in links if r['reference'] is not None}
    order = {r['frame']:(i,r['t']) for i,r in enumerate(frames)}
    observations = {(r['frame'],o['track']):o for r in frames for o in r['observations']}
    assigned = {(order[r['frame']][0],r['reference']):observations[r['frame'],r['track']]
                for r in links if r['reference'] is not None}
    tracks = defaultdict(list)
    for key,(state,_) in sorted(values.items()):
        i,actor = key
        if (key in labels)!=(state!='miss'):
            raise ValueError('invalid assignment')
        tracks[actor].append((*order[i],state,labels.get(key)))
    return tracks,assigned


def detail(clips,gaps):
    seen = set()
    for clip,group,scene,arms in clips:
        if set(arms)!=set(ARMS) or clip in seen:
            raise ValueError('incomplete or duplicate clip')
        seen.add(clip)
        common = None
        for arm in ARMS:
            tracks,assigned = trace(scene,arms[arm])
            signature = {k:[r[:2] for r in v] for k,v in tracks.items()}
            if common is None:
                common = signature
            if signature!=common:
                raise ValueError('unmatched camera times or visibility')
            for actor,samples in sorted(tracks.items()):
                role = 'target' if actor==scene[1] else 'secondary'
                for j,segment in enumerate(episodes(samples)):
                    key = dict(clip=clip,group=group,arm=arm,role=role,actor=actor,episode=j)
                    interruptions = list(gap_rows(segment,actor,assigned))
                    stats = measure_episode(segment,actor)
                    if stats['interruptions']!=len(interruptions):
                        raise ValueError('inconsistent interruption count')
                    gaps.extend(dict(**key,**r) for r in interruptions)
                    yield dict(**key,**stats)


def reconcile(data,reference):
    totals = defaultdict(Counter)
    for r in data:
        totals[r['clip'],r['role'],r['arm']].update(projected=r['visible'],missed=r['missed'],
            abstained=r['withheld'],correct=r['correct'],wrong=r['wrong'])
    for r in reference:
        key = r['scope'],r['role'],r['arm']
        if key not in totals or any(n!=int(r[k]) for k,n in totals.pop(key).items()):
            raise ValueError('coverage differs from original fleet audit')
    if totals or not data:
        raise ValueError('incomplete coverage audit')


def summarize(data):
    grouped = defaultdict(list)
    for r in data:
        grouped[r['group'],r['role'],r['arm']].append(r)
    for (group,role,arm),batch in sorted(grouped.items()):
        first = [r['first_correct_ms'] for r in batch if r['first_correct_ms'] is not None]
        steady = [r['first_sustained_ms'] for r in batch if r['first_sustained_ms'] is not None]
        recovery = [r['longest_recovery_ms'] for r in batch if r['longest_recovery_ms'] is not None]
        yield dict(group=group,role=role,arm=arm,episodes=len(batch),
                   never_correct=len(batch)-len(first),never_sustained=len(batch)-len(steady),
                   first_correct_ms_median=median(first) if first else None,
                   sustained_ms_median=median(steady) if steady else None,
                   sustained_ms_max=max(steady,default=None),
                   interruptions=sum(r['interruptions'] for r in batch),
                   longest_recovery_ms=max(recovery,default=None),
                   longest_unanswered_span_ms=max(r['longest_unanswered_span_ms'] for r in batch),
                   **{k:sum(r[k] for r in batch) for k in ('visible','correct','wrong','missed','withheld')})


def audit(folder):
    plan,index = bind(folder)
    prior = folder/'audit'
    marker = read(prior/'receipt.json')
    if (marker['protocol']!=identifier(plan) or marker['inputs']!=identifier(index)
            or marker['results']['clip.csv']!=digest(prior/'clip.csv')):
        raise ValueError('unverified development inputs')
    gaps = []
    data = list(detail(completed_clips(folder,index,STORE),gaps))
    reconcile(data,rows(prior,'clip.csv'))
    return data,list(summarize(data)),gaps


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.source.isidentifier() or not a.name.isidentifier() or dest.exists():
        p.error('provide local names and a fresh output')
    data,summary,gaps = audit(ROOT/a.source)
    dest.mkdir()
    table(dest/'episodes.csv',data)
    table(dest/'summary.csv',summary)
    if gaps:
        table(dest/'gaps.csv',gaps)
    for row in summary:
        print(row)
