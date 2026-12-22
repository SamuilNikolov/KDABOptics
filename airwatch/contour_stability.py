"""Measure the contour-loss effect across matched training seeds on fixed development scenes."""
import argparse
from itertools import product
from statistics import mean

from .contour_replay import ARMS,GROUPS,recipes
from .decision_timeline import rows
from .material_trials import AIRFRAMES,PASSES,COATS
from .recordings import MODELS,read
from .score import table
from .weather_data import ROOT


def training_signature(receipt,name,seed):
    spec = dict(receipt['training'])
    if spec.pop('seed')!=seed or spec.pop('experiment')!=name:
        raise ValueError('experiment name or seed differs')
    unique = (spec.pop('initial_sha256'),spec.pop('batch_sha256'))
    weights = tuple(receipt['models'][k]['consistency'] for k in ARMS)
    return (spec,weights,receipt['fixed']),unique


def indexed(data,fields,expected):
    result = {}
    for row in data:
        key = tuple(row[k] for k in fields)
        if key in result:
            raise ValueError('duplicate evaluation row')
        result[key] = row
    if set(result)!=set(expected):
        raise ValueError('missing or unexpected evaluation row')
    return result


def pair_counts(actor,phase,group,metric,total,before,after):
    if total<1 or not (0<=before<=total and 0<=after<=total):
        raise ValueError('invalid counts')
    return dict(group=group,actor=actor,phase=phase,metric=metric,n=total,
                control=before,contour=after,delta=after-before)


def counts(name,paint,weather):
    material = indexed(paint,('actor','phase'),product(AIRFRAMES,PASSES))
    wx = indexed(weather,('group','actor','run'),
                 product(GROUPS,('all',*MODELS),[name+a+'Weather' for a in ARMS]))
    for (actor,phase),r in sorted(material.items()):
        ticks,n,missed = (int(r[k]) for k in ('ticks','exposures','missed'))
        if (r['experiment']!=name or r['rule']!='published' or ticks!=540 or n!=ticks*len(COATS)
                or not 0<=missed<=n):
            raise ValueError('unexpected physical material test')
        metrics = ('correct','wrong','abstained','all_correct')
        for arm in ('base','variant'):
            if sum(int(r[arm+'_'+k]) for k in metrics[:3])+missed!=n:
                raise ValueError('inconsistent paint totals')
        if int(r['variant_correct'])-int(r['base_correct'])!=int(r['gained'])-int(r['lost']):
            raise ValueError('inconsistent matched gains')
        for k in metrics:
            yield pair_counts(actor,phase,'paint',k,ticks if k=='all_correct' else n,
                              int(r['base_'+k]),int(r['variant_'+k]))
        yield pair_counts(actor,phase,'paint','missed',n,missed,missed)

    primary = ('correct','wrong','missed','abstained')
    for group in GROUPS:
        for actor in ('all',*MODELS):
            a,b = (wx[group,actor,name+arm+'Weather'] for arm in ARMS)
            n = int(a['visible'])
            if any(a[k]!=b[k] for k in ('visible','missed','secondary','observations')):
                raise ValueError('different detections in matched weather trials')
            for row in (a,b):
                if sum(int(row[k]) for k in primary)!=n or any(int(row[k])<0 for k in primary):
                    raise ValueError('inconsistent weather totals')
                if int(row['secondary_correct'])+int(row['secondary_wrong'])!=int(row['secondary_calls']):
                    raise ValueError('inconsistent background calls')
                if actor=='all':
                    for k in (*primary,'visible','secondary','secondary_correct','secondary_wrong'):
                        if int(row[k])!=sum(int(wx[group,m,row['run']][k]) for m in MODELS):
                            raise ValueError('inconsistent aircraft subtotals')
            if actor in ('all',*AIRFRAMES):
                for k in primary:
                    yield pair_counts(actor,'pooled',group,k,n,int(a[k]),int(b[k]))
            if actor=='all':
                for k in ('secondary_correct','secondary_wrong'):
                    yield pair_counts(actor,'pooled',group,k,int(a['secondary']),int(a[k]),int(b[k]))


def aggregate(records):
    """Report signed changes within seed. Each seed gets one vote per outcome."""
    if len(records)<2:
        raise ValueError('need at least two distinct seeds')
    for paired in zip(*records.values(),strict=True):
        first = paired[0]
        common = {k:first[k] for k in ('group','actor','phase','metric','n')}
        if any(r[k]!=v for r in paired for k,v in common.items()):
            raise ValueError('different scenes or denominators across seeds')
        diff = [r['delta'] for r in paired]
        yield dict(**common,seeds=len(paired),
                   control_mean=round(mean(r['control'] for r in paired),3),
                   contour_mean=round(mean(r['contour'] for r in paired),3),
                   mean_delta=round(mean(diff),3),min_delta=min(diff),max_delta=max(diff),
                   positive=sum(d>0 for d in diff),negative=sum(d<0 for d in diff),
                   tied=diff.count(0))


def finishes(name,clips,paired):
    """Keep per-finish coverage, including abstentions, apart from all-five agreement."""
    groups = indexed(clips,('actor','phase','coat'),product(AIRFRAMES,PASSES,COATS))
    totals = indexed(paired,('actor','phase'),product(AIRFRAMES,PASSES))
    fields = ('correct','wrong','abstained','missed')
    for (actor,phase),total in sorted(totals.items()):
        subset = [groups[actor,phase,c] for c in COATS]
        for coat,r in zip(COATS,subset,strict=True):
            if r['experiment']!=name or r['base_missed']!=r['variant_missed']:
                raise ValueError('different detections or training experiment')
            for side in ('base','variant'):
                if sum(int(r[side+'_'+k]) for k in fields)!=540:
                    raise ValueError('incomplete per-finish counts')
            for k in fields:
                yield pair_counts(actor,phase,'paint_'+coat,k,540,int(r['base_'+k]),int(r['variant_'+k]))
        for side in ('base','variant'):
            for k in fields:
                key = side+'_'+k
                if sum(int(r[key]) for r in subset)!=int(total['missed' if k=='missed' else key]):
                    raise ValueError('finish counts disagree with overall material replay')


def analyze(seeds):
    if len(set(seeds))!=len(seeds) or any(s<1 for s in seeds):
        raise ValueError('expected distinct positive training seeds')
    records = {}
    reference = None
    seen = [set(),set()]
    for seed in sorted(seeds):
        name = 'Pair'+str(seed)
        folder = ROOT/(name+'Comparison')
        receipt = read(folder/'manifest.json')
        if receipt!=recipes(name):
            raise ValueError('training receipt or exported models changed')
        signature,unique = training_signature(receipt,name,seed)
        if reference is not None and reference!=signature:
            raise ValueError('different training settings, clips or frozen networks')
        reference = signature
        for key,history in zip(unique,seen,strict=True):
            if key in history:
                raise ValueError('reused initialization or minibatch stream')
            history.add(key)
        paint = list(rows(folder,'paired.csv'))
        records[seed] = list(counts(name,paint,rows(folder,'weather.csv')))
        records[seed].extend(finishes(name,rows(folder,'clips.csv'),paint))
    return records,list(aggregate(records))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seeds',nargs='+',required=True,type=int)
    args = p.parse_args()
    out = ROOT/args.name
    if not args.name.isidentifier() or out.exists():
        p.error('use a new local output name')
    records,stats = analyze(args.seeds)
    out.mkdir(exist_ok=False)
    table(out/'counts.csv',[dict(seed=s,**row) for s,group in records.items() for row in group])
    table(out/'summary.csv',stats)
    print('Compared',len(records),'seeds on',len(stats),'matched outcomes')


if __name__=='__main__':
    main()
