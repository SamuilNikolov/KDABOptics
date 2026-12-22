"""Paired width experiment on the ten development films and their Diamond repaint probes."""
import argparse
from statistics import mean,median
import numpy as np

from .broad_trial import inputs,plan,receipt
from .paint_stability import PROBES,aggregate,load_paint,read_probes
from .recipe_repeat import paired as paired_rates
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


def persistence(states,indices,aspect,width):
    """Count exposures once, separating recurring mistakes from unanswered frames."""
    y = np.asarray(states)
    idx = np.asarray(indices)
    geometry = np.asarray([aspect,width],float)
    if (y.ndim!=2 or not y.size or idx.shape!=(y.shape[1],) or np.any(np.diff(idx)<=0)
            or not np.isin(y,OUTCOMES).all() or geometry.shape!=(2,len(idx))
            or not np.isfinite(geometry).all() or np.any(geometry[1]<=0)
            or np.any((geometry[0]<0)|(geometry[0]>180))):
        raise ValueError('invalid development exposure matrix')
    hist = {k:(y==k).sum(axis=0) for k in OUTCOMES}
    n = len(y)
    wrong = hist['wrong']
    rows = []
    for count in np.unique(wrong):
        mask = wrong==count
        runs = np.split(idx[mask],np.flatnonzero(np.diff(idx[mask])!=1)+1)
        rows.append(dict(runs=n,wrong_per_frame=int(count),frames=int(mask.sum()),
                         any_correct=int((hist['correct'][mask]>0).sum()),
                         all_correct=int((hist['correct'][mask]==n).sum()),
                         no_calls=int(((hist['correct'][mask]+count)==0).sum()),
                         longest_consecutive_frames=max(map(len,runs)),
                         median_aspect_deg=round(float(np.median(geometry[0,mask])),3),
                         median_width_px=round(float(np.median(geometry[1,mask])),2),
                         **{k:int(v[mask].sum()) for k,v in hist.items()}))
    return rows


def totals(report,seeds):
    """Reconcile unique-exposure counts with per-training and per-aircraft totals."""
    if not seeds or len(set(seeds))!=len(seeds):
        raise ValueError('use distinct seeds')
    for actor,phase in SUBSETS:
        part = [r for r in report['persistence'] if actor in ('all',r['actor']) and phase in ('all',r['phase'])]
        for area in ('rain',*PROBES):
            sums = []
            for family in (*CONTROLS,'Broad'):
                data = [r for r in report['rain' if area=='rain' else 'paint']
                        if (r['family'],r['actor'],r['phase'],r.get('area','rain'))==(family,actor,phase,area)]
                if sorted(r['seed'] for r in data)!=sorted(seeds) or len({r['n'] for r in data})!=1:
                    raise ValueError('missing or mismatched seed')
                fields = ('n',*OUTCOMES)
                if area!='rain':
                    fields+=('paired','switches','lost_calls','gained_calls','changed')
                row = {k:sum(r[k] for r in data) for k in fields}
                if sum(row[k] for k in OUTCOMES)!=row['n'] or row['n']<=0:
                    raise ValueError('inconsistent decision counts')
                if area!='rain' and row['changed']!=row['switches']+row['lost_calls']+row['gained_calls']:
                    raise ValueError('inconsistent paint transitions')
                sums.append(row)
                yield dict(actor=actor,phase=phase,area=area,family=family,seeds=' '.join(map(str,seeds)),**row)
            if len({r['n'] for r in sums})!=1:
                raise ValueError('unequal opportunities across recipes')
            if area=='rain' and (sum(r['frames'] for r in part)*len(seeds)!=sums[0]['n']
                    or any(sum(r[k] for r in part)!=sum(r[k] for r in sums) for k in OUTCOMES)):
                raise ValueError('exposure and training counts disagree')


def width_effects(samples,seeds,metric):
    """Measure the two width changes separately, then their difference within seed."""
    index = {(r['family'],r['seed']):(r[metric],r['n']) for r in samples}
    if (len(index)!=len(samples) or len(set(seeds))!=len(seeds)
            or set(index)!={(f,s) for f in (*CONTROLS,'Broad') for s in seeds}
            or len({r['n'] for r in samples})!=1):
        raise ValueError('expected matched width experiments')
    shifts = []
    effects = []
    for base,wide in (('Balanced','Broad'),('Twin','Wide')):
        a,b = [{s:index[f,s] for s in seeds} for f in (base,wide)]
        effects.append(dict(contrast=wide+'-'+base,**paired_rates(a,b)))
        shifts.append([b[s][0]-a[s][0] for s in seeds])
    n = samples[0]['n']
    diff = [100*(high-low)/n for low,high in zip(*shifts,strict=True)]
    effects.append(dict(contrast='interaction',mean_pp=round(mean(diff),4),median_pp=round(median(diff),4),
                        min_pp=round(min(diff),4),max_pp=round(max(diff),4),
                        increased=sum(x>0 for x in diff),tied=diff.count(0),decreased=sum(x<0 for x in diff)))
    return effects


def effects(report,seeds):
    for actor,phase in SUBSETS:
        for area in ('rain',*PROBES):
            data = [r for r in report['rain' if area=='rain' else 'paint']
                    if (r['actor'],r['phase'],r.get('area','rain'))==(actor,phase,area)]
            for metric in OUTCOMES+(() if area=='rain' else ('changed','switches')):
                for change in width_effects(data,seeds,metric):
                    yield dict(actor=actor,phase=phase,area=area,metric=metric,
                               seeds=' '.join(map(str,seeds)),**change)


def study(seeds):
    if not seeds or len(set(seeds))!=len(seeds):
        raise ValueError('use distinct completed seeds')
    for seed in seeds:
        verify(seed)
    controls = completed(ROOT,CONTROLS)
    clips,geometry = {},{}
    for k,a,p,idx,aspect,width,*_ in observations():
        clips[k] = (a,p,idx)
        geometry[k] = (aspect,width)
    report = dict(rain=[],transitions=[],paint=[],timing=[],persistence=[])
    decisions = []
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
            states,angles = zip(*results[family])
            if family==CONTROLS[0]:
                reference = angles
            elif not np.array_equal(reference,angles,equal_nan=True):
                raise ValueError('width comparison changed localized observations')
            decisions.append(states)
            report['timing'].append(dict(seed=seed,family=family,
                                         worst_clip_ms95=metrics(folder,False)['p95']))
        for key,rows in compare(clips,seed,results,paint,PAIRS).items():
            report[key].extend(rows)
    offset = 0
    matrix = np.array(decisions)
    for k,(actor,phase,idx) in clips.items():
        part = matrix[:,offset:offset+len(idx)]
        for row in persistence(part,idx,*geometry[k]):
            report['persistence'].append(dict(actor=actor,phase=phase,seeds=' '.join(map(str,seeds)),**row))
        offset+=len(idx)
    report['totals'] = list(totals(report,seeds))
    if len(seeds)>1:
        report['effects'] = list(effects(report,seeds))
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
