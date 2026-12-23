"""Separate skipped opportunities from classification changes at matching scene times."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .native_pose import longest
from .rate_replay import ROOT,STORE,MODES,manifest,check
from .recordings import MODELS,read
from .reserve_audit import EXTRA,timing
from .reserve_protocol import digest,identifier,write_once
from .reserve_run import verified
from .score import table
from .track_audit import reference_scene
from .weather_fleet import measure,summary

BASE = 'full30'
PAIRS = [(BASE,m) for m in MODES]+[('regular15','burst15')]


def inputs(source,folder,plan):
    receipt = read(folder/'complete.json')
    token = identifier(plan)
    data = receipt['data']
    if (receipt['sha256']!=identifier(data) or data['plan']!=token
            or len(data['records'])!=80 or read(folder/'plan.json')!=plan):
        raise ValueError('invalid sampling replay receipt')
    controls = read(source/'complete.json')['data']['records']
    files = {}
    for clip in plan['sources']:
        for mode in (BASE,*MODES):
            if mode==BASE:
                path = source/f'{clip}_guarded.json'
                key = dict(clip=clip,plan=plan['control']['plan'],method='guarded')
                expected = controls[path.name]
            else:
                path = folder/f'{clip}_{mode}.json'
                key = dict(clip=clip,plan=token,mode=mode)
                expected = data['records'][path.name]
            frames,checksum = verified(path,key)
            if len(frames)!=540 or checksum!=expected:
                raise ValueError('incomplete or modified observation')
            files[clip,mode] = path,key,expected
    return files


def recordings(source,folder,plan):
    files = inputs(source,folder,plan)
    for clip,meta in sorted(plan['sources'].items()):
        group = {}
        scene = reference_scene(STORE/meta['path'])
        for mode in (BASE,*MODES):
            path,key,expected = files[clip,mode]
            frames,checksum = verified(path,key)
            if checksum!=expected:
                raise ValueError('observation changed during evaluation')
            if mode!=BASE:
                check(scene[0].scene,frames,mode)
            elif any(r['compute_ms'] is None for r in frames):
                raise ValueError('missing full-rate analysis')
            group[mode] = frames
        yield tuple(clip.split('_')[:3]),scene,group


def paired(series):
    baseline,variant = summary(series)
    diffs = [(a[0],b[0]) for a,b in zip(*series,strict=True)]
    return dict(shared=baseline['projected'],baseline_correct=baseline['correct'],
                variant_correct=variant['correct'],baseline_wrong=baseline['wrong'],variant_wrong=variant['wrong'],
                gained=sum(a!='correct' and b=='correct' for a,b in diffs),
                lost=sum(a=='correct' and b!='correct' for a,b in diffs),
                localized_both=baseline['paired'],baseline_deg95=baseline['paired_deg95'],
                variant_deg95=variant['paired_deg95'])


def cost(samples,exposures):
    # Each interval ends at the next sampled tick or the clip boundary.
    durations,intervals = np.asarray(samples,float).T
    return dict(**timing(durations),analysis_ms_per_scene_s=round(float(durations.sum()*30/exposures),4),
                over_next_tick=int((durations>intervals*1000/30).sum()),
                max_interval_ms=round(float(intervals.max()*1000/30),4))


def compare(clips):
    seen = set()
    coverage,extra = defaultdict(Counter),defaultdict(Counter)
    cpu = defaultdict(list)
    joint = defaultdict(lambda:[[],[]])
    errors = []
    for case,scene,group in clips:
        actor,phase,coat = case
        if case in seen or scene[1]!=actor or set(group)!={BASE,*MODES}:
            raise ValueError('duplicate clip or inconsistent experiment')
        seen.add(case)
        scopes = [case,(actor,phase,'all'),('all','all',coat),('all','all','all')]
        outcomes = {}
        for mode,frames in group.items():
            links = []
            stats,values = measure(scene,frames,links_out=links)
            ticks = [r['frame'] for r in frames if r['compute_ms'] is not None]
            if not ticks or ticks[0]!=0 or [r['frame'] for r in frames]!=list(range(len(frames))):
                raise ValueError('missing source clock')
            if any(r['observations'] and r['compute_ms'] is None for r in frames):
                raise ValueError('skipped exposure with observations')
            for r in links:
                value = r['visual']
                if value!=r['prediction'] or value not in (None,*MODELS):
                    raise ValueError('unexpected visual override')
                if value and value!=r['reference']:
                    errors.append(dict(actor=actor,phase=phase,coat=coat,mode=mode,
                                       frame=r['frame'],track=r['track'],role=r['match'],
                                       reference=r['reference'],predicted=value))
            samples = [(frames[i]['compute_ms'],j-i) for i,j in zip(ticks,ticks[1:]+[len(frames)],strict=True)]
            active = set(ticks)
            outcomes[mode] = {k:v for k,v in values.items() if k[0] in active}
            if any((i,actor) not in values for i in range(len(frames))):
                raise ValueError('incomplete primary projection')
            gap = longest((i not in active or values[i,actor][0]!='correct') for i in range(len(frames)))
            for scope in scopes:
                cpu[scope,mode].extend(samples)
                extra[scope,mode].update({k:stats[k] for k in EXTRA})
                extra[scope,mode]['exposures'] += len(frames)
                extra[scope,mode]['longest_no_correct_frames'] = max(extra[scope,mode]['longest_no_correct_frames'],gap)
                for (i,ref),(state,_) in values.items():
                    role = 'target' if actor==ref else 'secondary'
                    coverage[scope,mode,role][state if i in active else 'skipped'] += 1
        for baseline,variant in PAIRS:
            a,b = outcomes[baseline],outcomes[variant]
            for k in sorted(a.keys() & b.keys()):
                role = 'target' if k[1]==actor else 'secondary'
                for scope in scopes:
                    pair = joint[scope,baseline,variant,role]
                    pair[0].append(a[k])
                    pair[1].append(b[k])
    if not seen:
        raise ValueError('empty rate comparison')
    counts,times,effects = [],[],[]
    for ((a,p,c),mode,role),n in sorted(coverage.items()):
        counts.append(dict(actor=a,phase=p,coat=c,mode=mode,role=role,projected=sum(n.values()),
                           skipped=n['skipped'],processed=sum(n.values())-n['skipped'],
                           correct=n['correct'],wrong=n['wrong'],missed=n['miss'],abstained=n['abstain']))
    for (scope,mode),samples in sorted(cpu.items()):
        stats = extra[scope,mode]
        a,p,c = scope
        times.append(dict(actor=a,phase=p,coat=c,mode=mode,**stats,**cost(samples,stats['exposures'])))
    for ((a,p,c),base,variant,role),series in sorted(joint.items()):
        effects.append(dict(actor=a,phase=p,coat=c,baseline=base,variant=variant,role=role,**paired(series)))
    return dict(coverage=counts,timing=times,effects=effects,errors=errors)


def audit(source,folder):
    dest = folder/'audit'
    if dest.exists() or not (folder/'complete.json').is_file():
        raise ValueError('expected completed unaudited trials')
    plan = manifest(source)
    result = compare(recordings(source,folder,plan))
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)/'audit'
        stage.mkdir()
        for name,rows in result.items():
            if rows:
                table(stage/(name+'.csv'),rows)
        write_once(stage/'receipt.json',dict(source=digest(folder/'complete.json'),plan=identifier(plan),
                   control=plan['control'],code=digest(Path(__file__)),
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('use local experiment names')
    result = audit(ROOT/args.source,ROOT/args.name)
    for section in ('coverage','timing','effects'):
        for row in result[section]:
            if row['actor']==row['coat']=='all' and row.get('role','target')=='target':
                print(row)
