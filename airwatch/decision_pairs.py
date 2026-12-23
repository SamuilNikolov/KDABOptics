"""Development screen of visual decisions on matching primary exposures, without retraining."""
import argparse
from collections import Counter,defaultdict
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from .broad_audit import verify
from .recordings import MODELS
from .reserve_protocol import digest,write_once
from .score import table
from .seed_stability import completed,read_clips,OUTCOMES
from .view_bench import observations,readout
from .weather_data import ROOT


FAMILIES = ('Balanced','Broad','Detect')
PAIRS = (('Balanced','Detect'),('Broad','Detect'),('Broad','Balanced'))
POLICIES = ('base','agree','veto','fill','union')
SIGNATURE = ('clip','frame','found','angle','anchor_px','other_tracks')
SCOPES = ('all',*MODELS,'landing_window')


def decide(a,b):
    """Only two published visual labels, with None for an abstention."""
    if a not in (None,*MODELS) or b not in (None,*MODELS):
        raise ValueError('invalid visual label')
    conflict = bool(a and b and a!=b)
    return dict(base=a,agree=a if a==b else None,veto=None if conflict else a,
                fill=a or b,union=None if conflict else a or b)


def outcome(found,label,actor):
    if not found:
        if label is not None:
            raise ValueError('type on a miss')
        return 'missed'
    return 'abstained' if not label else 'correct' if label==actor else 'wrong'


def match(rows):
    if len(rows)!=len(FAMILIES) or len({tuple(row[k] for k in SIGNATURE) for row in rows})!=1:
        raise ValueError('different exposure or localization')
    labels = {k:r['prediction'] or None for k,r in zip(FAMILIES,rows,strict=True)}
    return {(a,b):decide(labels[a],labels[b]) for a,b in PAIRS}


def screen(seed,clips,expected):
    lookup = {k.replace('/','_'):v for k,v in clips.items()}
    if len(lookup)!=len(clips):
        raise ValueError('ambiguous clip')
    records,files = [],{}
    for family in FAMILIES:
        path = ROOT/f'LiveRate{family}{seed}'/'frames.csv'
        files[path.parent.name] = digest(path)
        with path.open(encoding='utf8') as f:
            records.append(list(csv.DictReader(f)))
        if digest(path)!=files[path.parent.name]:
            raise ValueError('changed source during read')
    states = defaultdict(Counter)
    actual = defaultdict(Counter)
    offsets = Counter()
    for rows in zip(*records,strict=True):
        decision = match(rows)
        key = rows[0]['clip']
        actor,phase,indices = lookup[key]
        i = int(rows[0]['frame'])
        if offsets[key]>=len(indices) or indices[offsets[key]]!=i:
            raise ValueError('unexpected exposure')
        offsets[key] += 1
        for family,row in zip(FAMILIES,rows,strict=True):
            status,_ = readout(row,actor)
            actual[family,actor,phase][status] += 1
        scopes = ['all',actor]
        if actor=='DA62' and phase=='landing' and 188<=i<=209:
            scopes.append('landing_window')
        for (a,b),outputs in decision.items():
            for policy,label in outputs.items():
                status = outcome(rows[0]['found']=='True',label,actor)
                for scope in scopes:
                    states[scope,a,b,policy][status] += 1
    for clip,(actor,phase,idx) in clips.items():
        for family in FAMILIES:
            counts = actual[family,actor,phase]
            ref = expected[family][actor,phase]
            if (ref['clip']!=clip or ref['visible']!=len(idx) or sum(counts.values())!=len(idx)
                    or any(counts[k]!=ref[k] for k in OUTCOMES)):
                raise ValueError('source summary mismatch')
    samples = []
    for scope in SCOPES:
        for a,b in PAIRS:
            for policy in POLICIES:
                c = states[scope,a,b,policy]
                samples.append(dict(seed=seed,scope=scope,first=a,second=b,policy=policy,
                                    n=sum(c.values()),**{k:c[k] for k in OUTCOMES}))
    return samples,files


def pooled(samples,seeds):
    lookup = {}
    for r in samples:
        k = r['scope'],r['first'],r['second'],r['policy'],r['seed']
        if k in lookup or r['n']<=0 or sum(r[f] for f in OUTCOMES)!=r['n']:
            raise ValueError('duplicate or inconsistent row')
        lookup[k] = r
    if len(lookup)!=len(SCOPES)*len(PAIRS)*len(POLICIES)*len(seeds):
        raise ValueError('incomplete screen')
    for scope in SCOPES:
        for a,b in PAIRS:
            base = [lookup[scope,a,b,'base',s] for s in seeds]
            for policy in POLICIES:
                batch = [lookup[scope,a,b,policy,s] for s in seeds]
                if len({r['n'] for r in batch+base})!=1 or any(
                        u['missed']!=v['missed'] for u,v in zip(base,batch,strict=True)):
                    raise ValueError('different opportunities')
                counts = {key:sum(r[key] for r in batch) for key in ('n',*OUTCOMES)}
                calls = counts['correct']+counts['wrong']
                delta = {key:[r[key]-q[key] for r,q in zip(batch,base,strict=True)]
                         for key in ('correct','wrong')}
                yield dict(scope=scope,first=a,second=b,policy=policy,seeds=' '.join(map(str,seeds)),
                           **counts,correct_delta=sum(delta['correct']),wrong_delta=sum(delta['wrong']),
                           error_among_calls_pct=round(100*counts['wrong']/calls,4) if calls else None,
                           fewer_errors=sum(x<0 for x in delta['wrong']),
                           more_correct=sum(x>0 for x in delta['correct']))


def study(dest,seeds):
    if dest.exists() or len(set(seeds))!=len(seeds) or not seeds:
        raise ValueError('need a fresh destination and distinct seeds')
    runs = completed(ROOT,('Balanced','Detect'))
    clips = {key:(a,p,idx) for key,a,p,idx,*_ in observations()}
    samples,inputs = [],{}
    for seed in seeds:
        verify(seed)
        expected = {family:runs[family][seed] for family in runs}
        expected['Broad'] = read_clips(ROOT/f'LiveRateBroad{seed}')
        rows,files = screen(seed,clips,expected)
        samples.extend(rows)
        inputs.update(files)
    totals = list(pooled(samples,seeds))
    with TemporaryDirectory(dir=dest.parent) as work:
        stage = Path(work)/'audit'
        stage.mkdir()
        table(stage/'samples.csv',samples)
        table(stage/'totals.csv',totals)
        write_once(stage/'receipt.json',dict(seeds=seeds,frames=inputs,code=digest(Path(__file__)),
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return totals


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('seeds',type=int,nargs='+')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('use a local study name')
    for row in study(ROOT/args.name,sorted(args.seeds)):
        if row['scope']=='all':
            print(*(row[k] for k in ('first','second','policy','correct','wrong','abstained','error_among_calls_pct')))
