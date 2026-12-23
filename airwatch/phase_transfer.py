"""Can a two-label decision learned on one maneuver transfer to the other?

The table sees only original development observations from the opposite maneuver.
Keep the last training repeat and all paint edits out of fitting.
"""
import argparse
from collections import Counter,defaultdict
import csv
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .decision_pairs import SIGNATURE,decide,outcome
from .paired_paint_audit import checked
from .paint_stability import PROBES,VARIANTS
from .recordings import MODELS,read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .seed_stability import read_clips,OUTCOMES
from .view_bench import readout,observations
from .weather_data import MODES,ROOT

TRAIN = tuple(range(811,822))
TEST = 822
COSTS = (1,5,20,100)
HEADS = ('Balanced','Detect')
OTHER = {'landing':'departure','departure':'landing'}


def vote(histogram,pair,cost):
    """Award one for a correct label, lose cost for a wrong label, zero to abstain."""
    if cost not in COSTS or len(pair)!=2 or any(x not in (None,*MODELS) for x in pair):
        raise ValueError('unexpected cost or proposed label')
    n = sum(histogram.values())
    for label in set(pair)-{None}:
        good = histogram.get(label,0)
        if good>cost*(n-good):
            return label
    return None


def fit(train):
    counts = {p:defaultdict(Counter) for p in MODES}
    seeds = set()
    for seed,phase,actor,found,pair in train:
        if seed not in TRAIN or phase not in OTHER or actor not in MODELS:
            raise ValueError('ineligible training example')
        seeds.add(seed)
        if found:
            counts[phase][pair][actor] += 1
    if seeds!=set(TRAIN):
        raise ValueError('incomplete training cohort')
    return {phase:{pair:{f'cost{c}':vote(hist,pair,c) for c in COSTS}
                   for pair,hist in counts[opposite].items()} for phase,opposite in OTHER.items()}


def apply(policy,pair):
    learned = policy.get(pair,{f'cost{c}':None for c in COSTS})
    return {**decide(*pair),**learned}


def records(seeds,clips,runs,hashes):
    for seed in seeds:
        source = []
        for head in HEADS:
            name = f'LiveRate{head}{seed}'
            p = ROOT/name/'frames.csv'
            if digest(p)!=hashes[name]:
                raise ValueError('mismatched decision source')
            with p.open(encoding='utf8') as f:
                source.append(list(csv.DictReader(f)))
        offsets = Counter()
        statuses = defaultdict(Counter)
        for a,b in zip(*source,strict=True):
            if any(a[k]!=b[k] for k in SIGNATURE):
                raise ValueError('different frame or localization')
            clip = a['clip']
            actor,phase,indices = clips[clip]
            i = offsets[clip]
            if i>=len(indices) or indices[i]!=int(a['frame']):
                raise ValueError('unmatched exposure')
            offsets[clip] += 1
            for head,row in zip(HEADS,(a,b),strict=True):
                statuses[head,actor,phase][readout(row,actor)[0]] += 1
            yield seed,phase,actor,a['found']=='True',(a['prediction'] or None,b['prediction'] or None)
        for head,(actor,phase,indices) in product(HEADS,clips.values()):
            ref = runs[head][seed][actor,phase]
            hist = statuses[head,actor,phase]
            if (ref['visible']!=len(indices) or sum(hist.values())!=len(indices)
                    or any(hist[k]!=ref[k] for k in OUTCOMES)):
                raise ValueError('incorrect source totals')


def score(test,policies):
    rows = defaultdict(Counter)
    for seed,phase,actor,found,pair in test:
        if seed!=TEST:
            raise ValueError('incorrect evaluation seed')
        for method,label in apply(policies[phase],pair).items():
            for p,a in [('all','all'),(phase,'all'),('all',actor),(phase,actor)]:
                rows[p,a,method][outcome(found,label,actor)] += 1
    for (p,a,m),c in sorted(rows.items()):
        yield dict(phase=p,actor=a,policy=m,n=sum(c.values()),**{k:c[k] for k in OUTCOMES})


def paint(policies):
    checked(TEST)
    folder = ROOT/f'PairedPaint{TEST}'
    report = read(folder/'receipt.json')
    stats = defaultdict(Counter)
    for name,checksum in report['records'].items():
        rec = read(folder/name)['data']
        if identifier(rec)!=checksum:
            raise ValueError('paint sample changed')
        actor,phase = (rec['identity'][k] for k in ('actor','phase'))
        for sample in zip(*(rec['data'][k] for k in VARIANTS),strict=True):
            decisions = [apply(policies[phase],(r['base'],r['stock']) if r else (None,None)) for r in sample]
            for method in decisions[0]:
                labels = {k:r[method] for k,r in zip(VARIANTS,decisions,strict=True)}
                for scope in ('all',actor):
                    stats[scope,'six',method].update(n=1,all_correct=int(set(labels.values())=={actor}),
                        any_wrong=int(bool(set(labels.values())-{actor,None})),
                        no_type=int(set(labels.values())=={None}),changed=int(len(set(labels.values()))>1))
                    for area,variants in PROBES.items():
                        counts = stats[scope,area,method]
                        for v in variants:
                            k = VARIANTS.index(v)
                            counts['n'] += 1
                            counts[outcome(sample[k] is not None,labels[v],actor)] += 1
                            counts['changed'] += labels[v]!=labels['original']
    for (scope,area,method),c in sorted(stats.items()):
        keys = ('all_correct','any_wrong','no_type') if area=='six' else OUTCOMES
        yield dict(actor=scope,area=area,policy=method,n=c['n'],changed=c['changed'],**{k:c[k] for k in keys})


def train():
    source = ROOT/'DecisionPairs821'
    receipt = read(source/'receipt.json')
    if receipt['seeds']!=list(TRAIN):
        raise ValueError('incorrect development cohort')
    clips = {clip.replace('/','_'):(a,p,i) for clip,a,p,i,*_ in observations()}
    runs = {h:{s:read_clips(ROOT/f'LiveRate{h}{s}') for s in TRAIN} for h in HEADS}
    learned = fit(records(TRAIN,clips,runs,receipt['frames']))
    rules = [dict(trained_on=OTHER[phase],tested_on=phase,balanced=a,stock=b,**row)
             for phase in MODES for (a,b),row in learned[phase].items()]
    return learned,rules,clips,digest(source/'receipt.json')


def study(dest,freeze):
    learned,rules,clips,source = train()
    spec = dict(code=digest(Path(__file__)),source=source,seeds=list(TRAIN),test=TEST,rules=rules)
    if freeze:
        dest.mkdir()
        write_once(dest/'rules.json',spec)
        return
    if read(dest/'rules.json')!=spec or (dest/'audit').exists():
        raise ValueError('expected a matching, unscored decision table')
    hashes = {f'LiveRate{h}{TEST}':digest(ROOT/f'LiveRate{h}{TEST}/frames.csv') for h in HEADS}
    runs = {h:{TEST:read_clips(ROOT/f'LiveRate{h}{TEST}')} for h in HEADS}
    rows = list(score(records([TEST],clips,runs,hashes),learned))
    painted = list(paint(learned))
    with TemporaryDirectory(dir=dest) as work:
        stage = Path(work)/'audit'
        stage.mkdir()
        for k,values in dict(rain=rows,paint=painted,rules=rules).items():
            table(stage/(k+'.csv'),values)
        write_once(stage/'receipt.json',dict(spec=identifier(spec),frames=hashes,
                   paint=digest(ROOT/f'PairedPaint{TEST}/receipt.json'),
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest/'audit')
    for row in rows:
        if row['actor']==row['phase']=='all':
            print(*(row[k] for k in ('policy','n',*OUTCOMES)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--freeze',action='store_true')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local name')
    study(ROOT/args.name,args.freeze)
