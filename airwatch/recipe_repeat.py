"""Compare training changes per matched seed on development rain and paired image edits."""
import argparse
from hashlib import sha256
from statistics import mean,median

from .paint_stability import report,PROBES
from .recordings import read
from .score import table
from .seed_stability import analyze,FAMILIES,SUBSETS
from .weather_data import ROOT,TRAIN


RECIPES = {'Unpaired':(True,0.,1.,1),'Balanced':(False,1.5,1.,1),
           'Twin':(False,3.,1.8,1),'Wide':(False,3.,1.8,2)}
PAIRS = [('Unpaired','Balanced'),('Balanced','Twin'),('Twin','Wide'),('Balanced','Wide')]


def check_recipe(meta,seed,mask):
    if set(meta)!=set(RECIPES):
        raise ValueError('incomplete recipe set')
    for family,spec in meta.items():
        if ((spec['seed'],spec['segment'],spec['groups'],spec['mask_seed'],spec['version'],spec['epochs'])
                !=(seed,mask,list(TRAIN),2703,1,20) or spec.get('hard_fraction',0)!=0 or
                tuple(spec[k] for k in ('plain','consistency','twin_weight','width'))!=RECIPES[family]):
            raise ValueError('unexpected training parameters')
    if (len({meta[k]['cache'] for k in ('Balanced','Twin','Wide')})!=1
            or meta['Unpaired']['cache']==meta['Balanced']['cache']):
        raise ValueError('unexpected outline training inputs')


def paired(before,after):
    """Use counts on common denominators. Jointly answered edits have varying denominators."""
    if before.keys()!=after.keys() or len(before)<2:
        raise ValueError('unmatched seeds')
    delta = []
    for seed in sorted(before):
        a,n = before[seed]
        b,m = after[seed]
        if n!=m or n<=0 or not (0<=a<=n and 0<=b<=n):
            raise ValueError('different opportunities or invalid counts')
        delta.append(100*(b-a)/n)
    return dict(mean_pp=round(mean(delta),4),median_pp=round(median(delta),4),
                min_pp=round(min(delta),4),max_pp=round(max(delta),4),
                increased=sum(v>0 for v in delta),tied=delta.count(0),decreased=sum(v<0 for v in delta))


def study(root,seeds):
    if len(set(seeds))!=len(seeds) or len(seeds)<2:
        raise ValueError('need distinct completed seeds')
    for seed in seeds:
        mask = sha256((root/f'Edge{seed}'/'mask.onnx').read_bytes()).hexdigest()
        check_recipe({k:read(root/f'{k}{seed}'/'head.json') for k in RECIPES},seed,mask)
    _,rain = analyze(root,FAMILIES,seeds)
    _,paint,_ = report(root,FAMILIES,seeds)
    samples = []
    for r in rain:
        samples.append(dict(family=r['family'],seed=r['seed'],actor=r['actor'],phase=r['phase'],
                            source='rain',n=r['visible'],correct=r['correct'],wrong=r['wrong'],
                            missed=r['missed'],withheld=r['abstained']))
    for r in paint:
        samples.append(dict(family=r['family'],seed=r['seed'],actor=r['actor'],phase=r['phase'],
                            source=r['area'],n=r['n'],correct=r['correct'],wrong=r['wrong'],
                            missed=r['missed'],withheld=r['abstained'],paired=r['paired'],
                            switches=r['switches'],changed=r['changed'],
                            gained=r['gained_calls'],lost=r['lost_calls']))
    idx = {(r['family'],r['seed'],r['actor'],r['phase'],r['source']):r for r in samples}
    if len(idx)!=len(samples):
        raise ValueError('duplicate result')
    deltas,totals = [],[]
    for actor,phase in SUBSETS:
        for source in ('rain',*PROBES):
            batch = {f:{s:idx[f,s,actor,phase,source] for s in seeds} for f in FAMILIES}
            scope = dict(actor=actor,phase=phase,source=source)
            for family,series in batch.items():
                numeric = [k for k in series[seeds[0]] if k not in ('family','seed',*scope)]
                c = {k:sum(r[k] for r in series.values()) for k in numeric}
                if sum(c[k] for k in ('correct','wrong','missed','withheld'))!=c['n']:
                    raise ValueError('inconsistent calls')
                totals.append(dict(**scope,family=family,**c))
            for a,b in PAIRS:
                metrics = ('correct','wrong','missed','withheld')
                for metric in metrics+(() if source=='rain' else ('changed','switches','gained','lost')):
                    pairs = [{s:(r[metric],r['n']) for s,r in batch[f].items()} for f in (a,b)]
                    deltas.append(dict(**scope,before=a,after=b,metric=metric,**paired(*pairs)))
    return dict(samples=samples,totals=totals,deltas=deltas)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seeds',nargs='+',type=int,required=True)
    a = p.parse_args()
    folder = ROOT/a.name
    if not a.name.isidentifier() or folder.exists():
        p.error('use a new local experiment name')
    results = study(ROOT,sorted(a.seeds))
    folder.mkdir()
    for k,items in results.items():
        table(folder/(k+'.csv'),items)
        print(k,len(items))
