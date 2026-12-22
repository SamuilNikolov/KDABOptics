"""Compare outline decisions on matched primary exposures from completed rain runs."""
import argparse
from collections import Counter,defaultdict
import csv
from math import isfinite

from .recordings import MODELS
from .score import table
from .seed_stability import completed,OUTCOMES
from .seed_votes import vote
from .weather_data import ROOT


HEADS = ('Balanced','Wide','Twin','Standard')
GROUPS = dict(shared=('Balanced','Wide','Twin'),mixed=('Balanced','Wide','Standard'),
              pair=('Balanced','Standard'))
CHECKS = ('clip','frame','found','other_tracks','angle','anchor_px')
TWIN = {'DA42':'DA62','DA62':'DA42'}


def decisions(rows):
    """No filenames, reference classes, association distances or truth flags enter a vote."""
    if set(rows)!=set(HEADS):
        raise ValueError('expected all outline heads')
    labels,leaders = {},{}
    for family,r in rows.items():
        labels[family] = label = r['prediction'] or None
        leaders[family] = leader = r['candidate'] or None
        if ((label and (label!=leader or label not in MODELS)) or (leader and leader not in MODELS)
                or r['visual_identified']!=('True' if label else 'False')):
            raise ValueError('inconsistent visual label')
    result = dict(labels)
    for group,members in GROUPS.items():
        rules = vote([labels[k] for k in members],[leaders[k] for k in members])
        for name,value in rules.items():
            if name=='majority' and len(members)==2:
                continue
            result[group+'_'+name] = value
    return result


def combine(batch):
    if len({tuple(r[k] for k in CHECKS) for r in batch.values()})!=1:
        raise ValueError('different localized observations')
    base = batch[HEADS[0]]
    if base['found']=='False':
        if any(r[k] for r in batch.values() for k in ('candidate','prediction','angle','anchor_px','visual_identified')):
            raise ValueError('unexpected prediction on a miss')
        return None
    if base['found']!='True' or not all(isfinite(float(base[k])) and float(base[k])>=0
                                       for k in ('angle','anchor_px')):
        raise ValueError('invalid localization')
    return decisions(batch)


def samples(root,runs,seed):
    clips = runs[HEADS[0]][seed]
    keys = {v['clip'].replace('/','_'):k for k,v in clips.items()}
    if len(keys)!=len(clips):
        raise ValueError('ambiguous clip identifiers')
    data = {}
    for family in HEADS:
        for k,v in runs[family][seed].items():
            if any(v[field]!=clips[k][field] for field in ('visible','clip')):
                raise ValueError('different trial sets')
        with (root/f'LiveRate{family}{seed}'/'frames.csv').open(encoding='utf8') as f:
            data[family] = list(csv.DictReader(f))
    by_clip = defaultdict(list)
    for group in zip(*data.values(),strict=True):
        base = group[0]
        key = keys[base['clip']]
        i = int(base['frame'])
        rows = by_clip[key]
        if i<0 or (rows and i<=rows[-1][0]):
            raise ValueError('repeated or disordered exposure')
        rows.append((i,combine(dict(zip(HEADS,group,strict=True)))))
    if by_clip.keys()!=clips.keys():
        raise ValueError('missing clip')
    for (actor,phase),rows in by_clip.items():
        for family in HEADS:
            ref = runs[family][seed][actor,phase]
            actual = Counter(outcome(actor,d,family) for _,d in rows)
            if any(actual[k]!=ref[k] for k in OUTCOMES):
                raise ValueError('frame results disagree with the completed summary')
        yield actor,phase,rows


def outcome(actor,d,policy):
    if d is None:
        return 'missed'
    if not d[policy]:
        return 'abstained'
    return 'correct' if d[policy]==actor else 'wrong'


def summarize(actor,rows):
    policies = next((tuple(d) for _,d in rows if d),None)
    if not policies:
        raise ValueError('no localized observations in clip')
    for policy in policies:
        counts = Counter()
        last,bad,longest = -2,0,0
        end = None
        for i,d in rows:
            state = outcome(actor,d,policy)
            control = outcome(actor,d,'Balanced')
            counts[state] += 1
            counts['gained_correct'] += state=='correct' and control!='correct'
            counts['lost_correct'] += control=='correct' and state!='correct'
            counts['new_wrong'] += state=='wrong' and control!='wrong'
            counts['removed_wrong'] += control=='wrong' and state!='wrong'
            if state=='wrong' and d[policy]==TWIN.get(actor):
                counts['twin_confusions'] += 1
            bad = (bad+1 if i==last+1 else 1) if state=='wrong' else 0
            if bad>longest:
                longest,end = bad,i
            last = i
        yield dict(policy=policy,visible=len(rows),longest_wrong_frames=longest,
                   wrong_start=end-longest+1 if longest else None,wrong_end=end,
                   **{k:counts[k] for k in (*OUTCOMES,'twin_confusions','gained_correct','lost_correct',
                                             'new_wrong','removed_wrong')})


def evaluate(root,seeds):
    if len(seeds)<2 or len(set(seeds))!=len(seeds):
        raise ValueError('choose at least two distinct seeds')
    runs = completed(root,HEADS)
    if any(not set(seeds)<=set(runs[k]) for k in HEADS):
        raise ValueError('each seed needs completed, full-rate replays for all four families')
    clips = []
    groups = defaultdict(list)
    signature = {}
    for seed in sorted(seeds):
        for a,p,rows in samples(root,runs,seed):
            indices = tuple(i for i,_ in rows)
            if signature.setdefault((a,p),indices)!=indices:
                raise ValueError('different frame selection across seeds')
            for r in summarize(a,rows):
                clips.append(dict(seed=seed,actor=a,phase=p,**r))
                for scope in (a,'all'):
                    groups[scope,r['policy']].append((seed,r))
    totals = []
    for (actor,policy),group in groups.items():
        sums = {k:sum(r[k] for _,r in group) for k in group[0][1]
                if k not in ('policy','longest_wrong_frames','wrong_start','wrong_end')}
        wrong = [sum(r['wrong'] for s,r in group if s==seed) for seed in seeds]
        totals.append(dict(actor=actor,policy=policy,seeds=' '.join(map(str,sorted(seeds))),**sums,
                           worst_seed_wrong=max(wrong),seeds_with_errors=sum(n>0 for n in wrong),
                           longest_wrong_frames=max(r['longest_wrong_frames'] for _,r in group)))
    return totals,clips


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--seeds',type=int,nargs='+',required=True)
    a = parser.parse_args()
    out = ROOT/a.name
    if not a.name.isidentifier() or out.exists():
        parser.error('use a fresh local output name')
    totals,clips = evaluate(ROOT,a.seeds)
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',totals)
    table(out/'clips.csv',clips)
    for r in totals:
        if r['actor']=='DA62':
            print(r['policy'],*(r[k] for k in (*OUTCOMES,'longest_wrong_frames','seeds_with_errors')))


if __name__=='__main__':
    main()
