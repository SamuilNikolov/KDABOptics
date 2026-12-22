"""Causal score and age screens on development images, leaving detection and poses unchanged."""
import argparse
from collections import Counter,defaultdict,deque
from itertools import product
from math import isfinite

from .detail_loss import ROOT,CASES,AIRFRAMES,PASSES,COATS,plan,digest,identifier,verified,setup,verify
from .recordings import MODELS,read
from .score import table
from .track_audit import associate,reference_scene
from .weather_fleet import verify_clock


LEVELS = (.30,.45)
RULES = ('raw','delay3','ordinary','gap30','gap45','history30','history45','spread30','spread45')


def screen(frames):
    """Use only visual history through the current exposure. No skipped calls feed the tracker."""
    prior = {}
    values = {}
    last = -float('inf')
    for f in frames:
        t = f['t']
        if not isfinite(t) or t<=last:
            raise ValueError('non-increasing observation time')
        last = t
        prior = {k:v for k,v in prior.items() if t-v[1]<=.45}
        for o in f['observations']:
            k = o['track']
            key = f['frame'],k
            if k is None or key in values:
                raise ValueError('invalid track')
            name,leader,scores = o['visual_model'],o['candidate'],o['model_scores']
            if (name!=o['model'] or (name and name!=leader) or set(scores)!=set(MODELS)
                    or any(not 0<=v<=1 for v in scores.values())
                    or (leader and scores.get(leader)!=max(scores.values()))):
                raise ValueError('inconsistent visual evidence')
            start,stamp,previous,histories = prior.get(k,(t,t,None,None))
            if not leader or leader!=previous or t-stamp>.15 or o.get('clutter_check'):
                histories = [deque(maxlen=5) for _ in LEVELS*2]
            best,second = sorted(scores.values(),reverse=True)[:2]
            gap = best-second
            ordinary = not (o.get('retained') or o.get('sustained'))
            good = ordinary and not o.get('rechecked') and not o.get('clutter_check')
            for j,(level,hits) in enumerate(zip(LEVELS*2,histories,strict=True)):
                while hits and t-hits[0]>6:
                    hits.popleft()
                spaced = j>=len(LEVELS)
                if name and good and gap>=level and (not spaced or not hits or t-hits[-1]>=.5-1e-8):
                    hits.append(t)
            prior[k] = start,t,leader,histories
            decisions = (True,t-start>=3,ordinary,*(gap>=v for v in LEVELS),*(len(q)==5 for q in histories))
            values[key] = {r:name if flag else None for r,flag in zip(RULES,decisions,strict=True)}
    return values


def score(scene,frames):
    rec,actor,gt = scene
    verify_clock(rec.scene,frames)
    labels = screen(frames)
    projected = {}
    audit,links = associate(rec,actor,gt,frames,projected=projected)
    primary = sum(a==actor for i,a in projected)
    counts = {k:Counter(target_missed=primary-audit['target'],
                        secondary_missed=len(projected)-primary-audit['secondary']) for k in RULES}
    for r in links:
        data = labels.pop((r['frame'],r['track']))
        if data['raw']!=r['visual']:
            raise ValueError('inconsistent published call')
        for rule,label in data.items():
            if r['reference']:
                state = 'withheld' if label is None else 'correct' if label==r['reference'] else 'wrong'
                counts[rule][r['match']+'_'+state] += 1
            elif label:
                counts[rule][r['match']+'_calls'] += 1
    if labels:
        raise ValueError('unaccounted tracks')
    return counts


FIELDS = [r+'_'+s for r in ('target','secondary') for s in ('correct','wrong','withheld','missed')]
FIELDS += ['edge_calls','duplicate_calls','unexplained_calls']


def review(clips):
    overall = defaultdict(Counter)
    details = []
    seen = set()
    for key,scene,frames in clips:
        actor,phase,coat,case = key
        if key in seen or actor!=scene[1]:
            raise ValueError('duplicate or mismatched pass')
        seen.add(key)
        for rule,tally in score(scene,frames).items():
            overall[case,rule].update(tally)
            details.append(dict(actor=actor,phase=phase,coat=coat,case=case,rule=rule,
                                **{k:tally[k] for k in FIELDS}))
    if not seen:
        raise ValueError('no recordings')
    totals = []
    for (case,rule),tally in overall.items():
        base = overall[case,'raw']
        totals.append(dict(case=case,rule=rule,**{k:tally[k] for k in FIELDS},
                           lost_correct=base['target_correct']-tally['target_correct'],
                           removed_wrong=base['target_wrong']-tally['target_wrong']))
    return totals,details


def detail(source):
    receipt = read(source/'complete.json')
    token = identifier(plan())
    if (receipt['plan']!=token or identifier(read(source/'plan.json'))!=token or
            len(receipt['records'])!=80 or digest(source/'summary.csv')!=receipt['tables']['summary.csv']):
        raise ValueError('unexpected detail study')
    for actor,phase,coat in product(AIRFRAMES,PASSES,COATS):
        path = verify(setup(actor,phase,coat,stepped=True,edge=1920))
        files = {k:digest(path/k) for k in ('Live.mp4','trial.json','timestamps.csv','film.json')}
        scene = reference_scene(path)
        for case in CASES:
            key = actor,phase,coat,case
            name = '_'.join(key)+'.json'
            expected = dict(plan=token,source=files,actor=actor,phase=phase,coat=coat,case=case)
            frames,checksum = verified(source/name,expected)
            if receipt['records'][name]!=checksum or len(frames)!=540:
                raise ValueError('unexpected observations')
            yield key,scene,frames


def fixed(source):
    from .fixed_audit import recordings
    for key,group in recordings(source):
        for mode,(scene,frames) in group.items():
            yield (*key,mode),scene,frames


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    p.add_argument('--fixed',action='store_true')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.name.isidentifier() or not a.source.isidentifier() or dest.exists():
        p.error('use local names and a new output')
    totals,clips = review((fixed if a.fixed else detail)(ROOT/a.source))
    dest.mkdir()
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(r['case'],r['rule'],r['target_correct'],r['target_wrong'])
