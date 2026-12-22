"""Measure paired type and availability changes on the completed WX_Heavy paint probes."""
import argparse
import csv
from itertools import product

from .paint_replay import VARIANTS
from .recordings import read
from .score import table
from .seed_stability import FAMILIES,SUBSETS,analyze
from .weather_data import ROOT,MODES
from .weather_follow import tasks,metrics


PROBES = {'tail':('red','blue','white'),'body':('neutral','stripe')}
COUNTS = ('n','found','decided','correct','detection_changes','decision_changes','paired','switches')


def compare(base,probe):
    """The same original exposure may appear in several comparisons."""
    n = base['n']
    for row in (base,probe):
        if (not 0<=row['correct']<=row['decided']<=row['found']<=row['n']
                or row['n']!=n or n<=0):
            raise ValueError('invalid or unpaired exposure counts')
    a,b = base['decided'],probe['decided']
    x,y = base['found'],probe['found']
    both,sw,d = probe['paired'],probe['switches'],probe['detection_changes']
    if (base['paired']!=a or any(base[k] for k in ('detection_changes','decision_changes','switches'))
            or not max(0,a+b-n)<=both<=min(a,b) or not 0<=sw<=both
            or probe['decision_changes']!=a+b-2*both or not abs(x-y)<=d<=min(x+y,2*n-x-y)
            or (x+y-d)%2 or x+y-d<2*both):
        raise ValueError('inconsistent detection, paired or switch counts')
    gained,lost = b-both,a-both
    delta = probe['correct']-base['correct']
    if (delta>gained+sw or -delta>lost+sw or sw>a+b-probe['correct']-base['correct']):
        raise ValueError('inconsistent correct and changed decisions')
    return dict(n=n,original_correct=base['correct'],correct=probe['correct'],
                wrong=b-probe['correct'],abstained=y-b,missed=n-y,
                detection_changes=d,gained_calls=gained,lost_calls=lost,paired=both,
                switches=sw,changed=gained+lost+sw)


def load_paint(root,family,seed):
    name = f'PaintCheck{family}{seed}'
    marker = read(root/'follow'/(name+'.json'))
    done = {f'Robust{seed}_detector',f'Edge{seed}_segment',f'Standard{seed}_segment',
            f'{family}{seed}_outline'}
    if not marker.get('completed') or marker['args']!=dict(tasks(done))[name]:
        raise ValueError(f'unexpected paint configuration for {name}')
    if metrics(root/name,True)!=marker['metrics']:
        raise ValueError(f'stale paint summary for {name}')
    return read_probes(root/name)


def read_probes(folder):
    data = {}
    with (folder/'full_paint.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            key = row['model'],row['group'].removeprefix('WX_Heavy_'),row['variant']
            if key in data or not row['group'].startswith('WX_Heavy_'):
                raise ValueError('unexpected or duplicate development paint trial')
            data[key] = {k:int(row[k]) for k in COUNTS}
    if set(data)!=set(product(('DA42','DA62'),MODES,VARIANTS)):
        raise ValueError('expected complete Diamond trials')
    return {(a,p,v):compare(data[a,p,'original'],r) for (a,p,v),r in data.items() if v!='original'}


def aggregate(records):
    if not records:
        raise ValueError('empty paint subset')
    total = {k:sum(r[k] for r in records) for k in records[0]}
    n = total['n']
    for key in ('original_correct','correct','wrong','abstained','missed','detection_changes',
                'gained_calls','lost_calls','changed'):
        total[key+'_rate'] = total[key]/n
    total['switch_rate'] = total['switches']/total['paired'] if total['paired'] else None
    return total


def report(root,families,seeds):
    if len(seeds)<2 or len(seeds)!=len(set(seeds)) or min(seeds)<1:
        raise ValueError('provide at least two distinct completed seed numbers')
    rain,_ = analyze(root,families,seeds)
    rates = {(r['family'],r['actor'],r['phase']):r for r in rain}
    signature = None
    results,detail,by_seed = [],[],[]
    for family in families:
        trials = {}
        for seed in sorted(seeds):
            data = load_paint(root,family,seed)
            observed = {k:r['n'] for k,r in data.items()}
            if signature is None:
                signature = observed
            if observed!=signature:
                raise ValueError('inconsistent paint exposure counts across seeds or families')
            trials[seed] = data
            for (a,p,v),r in sorted(data.items()):
                detail.append(dict(family=family,seed=seed,actor=a,phase=p,variant=v,**r))
        for actor,phase in SUBSETS:
            live = rates[family,actor,phase]
            for area,variants in PROBES.items():
                scope = dict(family=family,actor=actor,phase=phase,area=area)
                groups = {}
                for seed,data in trials.items():
                    groups[seed] = [r for (a,p,v),r in data.items()
                                    if actor in ('all',a) and phase in ('all',p) and v in variants]
                per_seed = {seed:aggregate(rows) for seed,rows in groups.items()}
                by_seed.extend(dict(scope,seed=seed,**r) for seed,r in per_seed.items())
                pooled = aggregate([r for group in groups.values() for r in group])
                worst = max(per_seed,key=lambda s:per_seed[s]['changed_rate'])
                results.append(dict(scope,seeds=live['seeds'],rain_correct=live['correct_rate_mean'],
                                    rain_wrong=live['wrong_rate_mean'],**pooled,
                                    worst_seed=worst,worst_change_rate=per_seed[worst]['changed_rate']))
    return results,by_seed,detail


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seeds',nargs='+',type=int,required=True)
    p.add_argument('--families',nargs='+',choices=FAMILIES,default=FAMILIES)
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('provide a new local report name')
    summary,seeds,detail = report(ROOT,a.families,a.seeds)
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    for name,rows in [('summary',summary),('seeds',seeds),('probes',detail)]:
        table(out/(name+'.csv'),rows)
    for r in summary:
        if r['actor']=='all':
            print(r['family'],r['area'],'changed',r['changed'],'of',r['n'],
                  'switches',r['switches'],'of',r['paired'],'lost',r['lost_calls'],'gained',r['gained_calls'])


if __name__=='__main__':
    main()
