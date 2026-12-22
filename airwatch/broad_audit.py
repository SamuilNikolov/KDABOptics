"""Paired width experiment on the ten development films and their Diamond repaint probes."""
import argparse
import numpy as np

from .broad_trial import inputs,plan,receipt
from .paint_stability import PROBES,aggregate,load_paint,read_probes
from .recordings import read
from .score import table
from .seed_stability import OUTCOMES,SUBSETS,completed,read_clips
from .view_bench import load_results,observations
from .weather_data import ROOT
from .weather_follow import metrics


CONTROLS = ('Balanced','Twin','Wide')
PAIRS = (('Balanced','Broad'),('Twin','Wide'),('Balanced','Twin'),('Broad','Wide'))


def verify(seed):
    expected,assets = inputs(seed)
    for name,args in plan(seed).items():
        marker = read(ROOT/name/'broad.json')
        if marker!=receipt(name,args,expected,assets):
            raise ValueError('stale receipt for '+name)
        if args[0]=='weather_head':
            assets = {**assets,name+'/outline.onnx':marker['outputs']['outline.onnx']}


def paired(before,after):
    a,b = np.asarray(before),np.asarray(after)
    if (a.ndim!=1 or a.shape!=b.shape or not len(a)
            or not np.isin(a,OUTCOMES).all() or not np.isin(b,OUTCOMES).all()):
        raise ValueError('invalid paired outcomes')
    row = dict(n=len(a))
    for k in OUTCOMES:
        x,y = a==k,b==k
        row[k+'_before'] = int(x.sum())
        row[k+'_after'] = int(y.sum())
        row[k+'_gained'] = int((~x & y).sum())
        row[k+'_lost'] = int((x & ~y).sum())
    row['right_to_wrong'] = int(((a=='correct') & (b=='wrong')).sum())
    row['wrong_to_right'] = int(((a=='wrong') & (b=='correct')).sum())
    return row


def probe_rows(paint):
    ref = None
    for family,probes in paint.items():
        signature = {k:r['n'] for k,r in probes.items()}
        if ref is None:
            ref = signature
        if signature!=ref:
            raise ValueError('unmatched repaint exposures')
        for actor,phase in SUBSETS:
            for area,variants in PROBES.items():
                rows = [r for (a,p,v),r in probes.items()
                        if actor in ('all',a) and phase in ('all',p) and v in variants]
                yield dict(family=family,actor=actor,phase=phase,area=area,**aggregate(rows))


def compare(clips,seed,results,paint,pairs):
    keys = [(a,p) for a,p,idx in clips.values() for _ in idx]
    if set(results)!=set(paint) or any(len(data)!=len(keys) for data in results.values()):
        raise ValueError('incomplete model results')
    rows,transitions = [],[]
    for actor,phase in SUBSETS:
        indices = [i for i,(a,p) in enumerate(keys) if actor in ('all',a) and phase in ('all',p)]
        scope = dict(seed=seed,actor=actor,phase=phase)
        calls = {}
        for family,data in results.items():
            states,angles = zip(*(data[i] for i in indices))
            calls[family] = states
            errors = [e for e in angles if np.isfinite(e)]
            rows.append(dict(**scope,family=family,n=len(indices),**{k:states.count(k) for k in OUTCOMES},
                             found_deg95=round(float(np.percentile(errors,95)),6) if errors else None))
        for a,b in pairs:
            transitions.append(dict(**scope,before=a,after=b,**paired(calls[a],calls[b])))
    return dict(rain=rows,transitions=transitions,
                paint=[dict(seed=seed,**r) for r in probe_rows(paint)])


def study(seeds):
    if not seeds or len(set(seeds))!=len(seeds):
        raise ValueError('use distinct completed seeds')
    for seed in seeds:
        verify(seed)
    controls = completed(ROOT,CONTROLS)
    clips = {k:(a,p,idx) for k,a,p,idx,*_ in observations()}
    report = dict(rain=[],transitions=[],paint=[],timing=[])
    for seed in seeds:
        results,paint = {},{}
        for family in (*CONTROLS,'Broad'):
            folder = ROOT/f'LiveRate{family}{seed}'
            if family=='Broad':
                expected = read_clips(folder)
                paint[family] = read_probes(ROOT/f'PaintCheckBroad{seed}')
            else:
                expected = controls[family][seed]
                paint[family] = load_paint(ROOT,family,seed)
            results[family] = load_results(folder,clips,expected)
            report['timing'].append(dict(seed=seed,family=family,
                                         worst_clip_ms95=metrics(folder,False)['p95']))
        for key,rows in compare(clips,seed,results,paint,PAIRS).items():
            report[key].extend(rows)
    return report


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('seeds',type=int,nargs='+')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.name.isidentifier() or dest.exists():
        p.error('use a fresh local result name')
    report = study(a.seeds)
    dest.mkdir()
    for key,rows in report.items():
        table(dest/(key+'.csv'),rows)
    for r in report['rain']:
        if r['phase']=='all':
            print(*(r[k] for k in ('seed','family','actor','n',*OUTCOMES,'found_deg95')))
