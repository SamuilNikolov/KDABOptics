"""Describe training-seed variation on the same ten WX_Heavy development clips.

Each seed gets one rate per outcome and subset. The range is descriptive.
Repeated seeds do not add flights or independent exposures.
"""
import argparse
import csv
from itertools import product
import re
from statistics import mean

from .recordings import MODELS,read
from .score import table
from .weather_data import ROOT,MODES
from .weather_follow import tasks,metrics

FAMILIES = ('Detect','Standard','Balanced','Twin','Unpaired','Wide')
OUTCOMES = ('correct','wrong','missed','abstained')
SUBSETS = [('all','all'),*product(('DA42','DA62'),('all',*MODES))]


def read_clips(folder):
    with (folder/'summary.csv').open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    clips = {}
    for r in rows:
        run,name = r['clip'].split('/')
        phase = run.removeprefix('WX_Heavy_')
        key = r['actor'],phase
        if (run!='WX_Heavy_'+phase or phase not in MODES or not name or
                'Reserve' in name or r['actor'] not in MODELS or key in clips):
            raise ValueError('unexpected or duplicate development clip in '+folder.name)
        if (r['runway'] or r['method']!='silhouette' or r['normalized']!='False' or
                r['crop_mode']!='native' or float(r['history_s'])!=1.2):
            raise ValueError('unexpected recognition settings in '+folder.name)
        n,found,called,right = (int(r[k]) for k in ('frames','found','visual_identified','visual_correct'))
        if not 0<=right<=called<=found<=n or n<=0:
            raise ValueError('invalid decision counts in '+folder.name)
        clips[key] = dict(clip=r['clip'],visible=n,correct=right,wrong=called-right,
                          missed=n-found,abstained=found-called)
    return clips


def completed(root,families):
    """Only weather_follow publishes the completion marker, after scoring."""
    runs = {family:{} for family in families}
    for marker in sorted((root/'follow').glob('LiveRate*.json')):
        match = re.fullmatch(r'LiveRate([A-Za-z]+)([1-9][0-9]*)',marker.stem)
        if not match or match[1] not in runs:
            continue
        family,seed = match.groups()
        folder = root/marker.stem
        info = read(marker)
        if not info.get('completed') or not (folder/'summary.csv').is_file():
            continue
        # Reconstruct the command without running it. This also checks the
        # detector, segmenter and outline seed, and excludes other datasets.
        done = {'Robust'+seed+'_detector','Edge'+seed+'_segment',
                'Standard'+seed+'_segment',family+seed+'_outline'}
        if info['args']!=dict(tasks(done))[marker.stem]:
            raise ValueError('unexpected follow command for '+marker.stem)
        clips = read_clips(folder)
        if len(clips)<len(MODELS)*len(MODES):
            continue
        if len({r['clip'] for r in clips.values()})!=len(clips) or metrics(folder,False)!=info['metrics']:
            raise ValueError('stale or inconsistent follow summary for '+marker.stem)
        runs[family][int(seed)] = clips
    return runs


def analyze(root=ROOT,families=FAMILIES,seeds=None):
    if not families or len(set(families))!=len(families) or not set(families)<=set(FAMILIES):
        raise ValueError('expected unique follow families')
    runs = completed(root,families)
    common = set.intersection(*(set(group) for group in runs.values()))
    if seeds is not None and (len(set(seeds))!=len(seeds) or not set(seeds)<=common):
        raise ValueError('requested seeds must be unique and complete across every selected family')
    seeds = sorted(common if seeds is None else seeds)
    if len(seeds)<2:
        raise ValueError('need at least two completed seeds shared by the selected families')
    reference = None
    summary,detail = [],[]
    for family,group in runs.items():
        for seed in seeds:
            signature = {key:(r['clip'],r['visible']) for key,r in group[seed].items()}
            if reference is None:
                reference = signature
            if signature!=reference:
                raise ValueError(f'unmatched clips or visible counts for {family}{seed}')
        for actor,phase in SUBSETS:
            scope = dict(family=family,actor=actor,phase=phase)
            rows = []
            for seed in seeds:
                selected = [r for (a,p),r in group[seed].items()
                            if actor in ('all',a) and phase in ('all',p)]
                n = sum(r['visible'] for r in selected)
                counts = {k:sum(r[k] for r in selected) for k in OUTCOMES}
                rows.append(dict(**scope,seed=seed,clips=len(selected),visible=n,**counts,
                                 **{k+'_rate':v/n for k,v in counts.items()},
                                 macro_correct_rate=mean(r['correct']/r['visible'] for r in selected)))
            detail.extend(rows)
            # Ties in correct rate prefer the larger wrong count, then the smaller seed.
            worst = min(rows,key=lambda r:(r['correct'],-r['wrong'],r['seed']))
            stats = dict(**scope,seeds=' '.join(map(str,seeds)),clips=worst['clips'],
                         visible_per_seed=worst['visible'],worst_seed=worst['seed'],
                         most_wrong_seed=max(rows,key=lambda r:r['wrong'])['seed'])
            for key in (*OUTCOMES,'macro_correct'):
                rates = [r[key+'_rate'] for r in rows]
                stats.update({key+'_rate_'+label:fn(rates) for label,fn in
                              [('mean',mean),('min',min),('max',max)]})
            summary.append(stats)
    return summary,detail


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name',nargs='?',help='optional new report directory under Results/Recognition/weather')
    p.add_argument('--families',nargs='+',choices=FAMILIES,default=FAMILIES)
    p.add_argument('--seeds',nargs='+',type=int,help='pin completed training seeds for reproducibility')
    a = p.parse_args()
    if a.name is not None and not a.name.isidentifier():
        p.error('use a local report name')
    summary,detail = analyze(families=a.families,seeds=a.seeds)
    if a.name:
        folder = ROOT/a.name
        folder.mkdir(exist_ok=False)
        table(folder/'summary.csv',summary)
        table(folder/'seeds.csv',detail)
    print('Same WX_Heavy clips per seed. Common seeds',summary[0]['seeds'])
    for row in summary:
        rates = [f"{k} {row[k+'_rate_mean']:.2%} [{row[k+'_rate_min']:.2%}, {row[k+'_rate_max']:.2%}]"
                 for k in OUTCOMES]
        print(row['family'],row['actor'],row['phase'],*rates,'lowest correct seed',row['worst_seed'])
