"""Evaluate agreement across foreground training seeds on the same Diamond paint exposures."""
import argparse
from collections import Counter,defaultdict

import numpy as np

from .contour_baseline import paired_settings
from .contour_replay import ARMS,recipes,digest
from .contour_stability import training_signature
from .material_trials import COATS
from .motion_delta import check_tracks,settings
from .paint_fleet import trials
from .paint_pairs import metrics
from .recordings import read
from .release import ReleaseGuard
from .score import table
from .weather_data import ROOT

RULES = ('raw','half_rate','ramp2','ramp3')


def vote(labels,candidates,*,age=None):
    """Use only published types and provisional leaders. Abstain on a tie."""
    if len(labels)<2 or len(labels)!=len(candidates) or any(
            c and c!=leader for c,leader in zip(labels,candidates)):
        raise ValueError('inconsistent published types')
    calls = Counter(k for k in labels if k)
    name,n = calls.most_common(1)[0] if calls else (None,0)
    result = dict(any_unopposed=name if len(calls)==1 else None,
                  all_leaders=name if name and all(k==name for k in candidates) else None,
                  majority=name if n*2>len(labels) else None,
                  unanimous=name if n==len(labels) else None)
    if age is not None:
        if not np.isfinite(age) or age<0:
            raise ValueError('invalid track age')
        for threshold in (1.5,3.):
            result[f'strict_until_{threshold:g}'] = (
                result['unanimous'] if age<threshold else result['all_leaders'])
    return result


def decisions(inputs):
    if len(inputs)<2:
        raise ValueError('expected multiple model runs')
    starts = {}
    guards = {rule:[ReleaseGuard(rule) for _ in inputs] for rule in RULES[1:]}
    out = {}
    for batch in zip(*inputs.values(),strict=True):
        t = batch[0]['t']
        if any(f['t']!=t or f['frame']!=batch[0]['frame'] for f in batch):
            raise ValueError('different exposure clocks')
        starts = {k:v for k,v in starts.items() if t-v[1]<=.45}
        for o in batch[0]['observations']:
            k = o['track']
            starts[k] = starts.get(k,(t,t))[0],t
        streams = [f['observations'] for f in batch]
        options = {'raw':streams}
        for rule,gates in guards.items():
            options[rule] = [[dict(o) for o in stream] for stream in streams]
            for gate,obs in zip(gates,options[rule],strict=True):
                gate.step(obs,t)
        for rule,streams in options.items():
            for obs in zip(*streams,strict=True):
                if len({o['track'] for o in obs})!=1:
                    raise ValueError('track mismatch')
                key = batch[0]['frame'],obs[0]['track']
                rules = out.setdefault(key,{})
                if rule in rules:
                    raise ValueError('duplicate observation')
                labels = [o['visual_model'] for o in obs]
                candidates = [o['candidate'] for o in obs]
                age = t-starts[key[1]][0]
                rules[rule] = {**dict(zip(inputs,labels)),**vote(labels,candidates,age=age)}
    return out


def verified(seeds):
    if len(seeds)<2 or len(set(seeds))!=len(seeds) or min(seeds)<1:
        raise ValueError('expected distinct positive training seeds')
    common = None
    seen = [set(),set()]
    for seed in seeds:
        name = 'Pair'+str(seed)
        receipt = recipes(name)
        signature,unique = training_signature(receipt,name,seed)
        if common is not None and common!=signature:
            raise ValueError('training conditions differ')
        common = signature
        for k,history in zip(unique,seen,strict=True):
            if k in history:
                raise ValueError('duplicate training stream')
            history.add(k)
        for phase,ref in [('Departure','SustainHD811'),('Land','SustainLand811')]:
            def config(tag):
                return settings(read(ROOT/tag/'params.json'),None)
            paired_settings(config(ref),[config(name+arm+phase) for arm in ARMS],
                            receipt,digest(ROOT/'Edge811/mask.onnx'))


def tally(trial,data):
    actor = trial['key'][0]
    labels = defaultdict(lambda:['']*len(trial['frames']))
    counts = defaultdict(Counter)
    seen = set()
    for r in trial['links']:
        key = r['frame'],r['track']
        if key in seen or key not in data:
            raise ValueError('mismatched association')
        seen.add(key)
        for rule,methods in data[key].items():
            for method,name in methods.items():
                k = rule,method
                counter = counts[k]
                role = r['match']
                if role=='target':
                    labels[k][r['frame']] = name or ''
                if role in ('target','secondary'):
                    state = 'abstain' if not name else 'correct' if name==r['reference'] else 'wrong'
                    counter[role+'_'+state] += 1
                elif name:
                    counter[role+'_calls'] += 1
    if seen!=data.keys():
        raise ValueError('missing track association')
    for k,c in counts.items():
        for role in ('target','secondary'):
            c[role+'_missed'] = trial['counts'][role+'_missed']
            for state in ('correct','wrong','abstain'):
                c[role+'_'+state] += 0
        for role in ('edge','duplicate','unexplained'):
            c[role+'_calls'] += 0
        yield k,c,labels[k]


def error_runs(inputs,links):
    """Summarize each primary error sequence after the label-only vote screen."""
    references = {(r['frame'],r['track']):r['reference'] for r in links if r['match']=='target'}
    for seed,frames in inputs.items():
        errors = defaultdict(list)
        starts = {}
        for f in frames:
            for o in f['observations']:
                key = f['frame'],o['track']
                start,last = starts.get(o['track'],(f['t'],f['t']))
                if f['t']-last>.45:
                    start = f['t']
                starts[o['track']] = start,f['t']
                if key not in references or not o['visual_model'] or o['visual_model']==references[key]:
                    continue
                first,second = sorted(o['model_scores'].values(),reverse=True)[:2]
                errors[o['track'],start,o['visual_model']].append((f['frame'],f['t']-start,first-second,
                    bool(o.get('retained')),bool(o.get('sustained')),bool(o.get('rechecked'))))
        for (track,start,label),values in errors.items():
            i,age,gap,retained,sustained,rechecked = zip(*values)
            yield dict(seed=seed,track=track,track_start_s=start,label=label,wrong=len(values),
                       first_frame=min(i),last_frame=max(i),first_age_s=round(min(age),5),
                       last_age_s=round(max(age),5),median_gap=round(float(np.median(gap)),5),
                       max_gap=round(max(gap),5),retained=sum(retained),sustained=sum(sustained),
                       rechecked=sum(rechecked))


def study(seeds):
    verified(seeds)
    total = defaultdict(Counter)
    sequences = defaultdict(dict)
    clips,errors = [],[]
    for trial in trials([ROOT/'SustainHD811',ROOT/'SustainLand811']):
        actor,phase,coat = trial['key']
        suffix = 'Land' if phase=='landing' else 'Departure'
        filename = '_'.join(trial['key'])+'.json'
        for arm in ARMS:
            inputs = {str(s):read(ROOT/f'Pair{s}{arm}{suffix}'/filename) for s in seeds}
            for frames in inputs.values():
                check_tracks(trial['frames'],frames)
            data = decisions(inputs)
            errors.extend(dict(arm=arm,actor=actor,phase=phase,coat=coat,**row)
                          for row in error_runs(inputs,trial['links']))
            for (rule,method),c,labels in tally(trial,data):
                total[arm,rule,method].update(c)
                sequences[arm,rule,method,actor,phase][coat] = labels
                clips.append(dict(arm=arm,rule=rule,method=method,actor=actor,phase=phase,coat=coat,**c))
    for (arm,rule,method,actor,phase),series in sequences.items():
        results = metrics(np.asarray([series[k] for k in COATS]),actor)
        total[arm,rule,method].update({k:results[k] for k in ('all_correct','repeat_changes','paint_changes')})
    return [dict(arm=a,rule=r,method=m,**c) for (a,r,m),c in total.items()],clips,errors


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--seeds',type=int,nargs='+',required=True)
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.name.isidentifier() or dest.exists():
        p.error('use a fresh local output')
    totals,clips,errors = study(sorted(a.seeds))
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    if errors:
        table(dest/'errors.csv',errors)
    for r in totals:
        if r['rule']=='raw':
            print(*(r[k] for k in ('arm','method','target_correct','target_wrong','all_correct',
                                    'secondary_correct','secondary_wrong')))


if __name__=='__main__':
    main()
