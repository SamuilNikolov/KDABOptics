"""Screen a second motion residual for uncertain silhouettes on the same tracks."""
import argparse
from collections import Counter

from .frame_study import counts
from .motion_delta import check_tracks
from .paint_fleet import trials
from .recordings import read,STORE
from .recheck import check_floor,check_frame
from .release import ReleaseGuard,OutlineCoverage,MotionSupport,select,interior
from .score import table
from .sensor_delta import config
from .sweep_delta import validate
from .weather_data import ROOT
from .track_audit import reference_scene,associate
from .weather_fleet import manifest,verify_clock

POLICIES = (None,'short','long','fallback','consensus','interior')
SUPPORT = {f'{path}_{n}':(path,n/100) for path in ('short','interior') for n in (25,50,75)}


def filtered(frames,lens):
    """Apply the same causal filters to each arm independently before selecting a source."""
    gate = ReleaseGuard('half_rate')
    coverage = OutlineCoverage(.5)
    for f in frames:
        obs = [dict(o) for o in f['observations']]
        gate.step(obs,f['t'])
        coverage.step(obs,f['t'])
        for o in obs:
            check_floor(o,0.)
            check_frame(o,lens.w,lens.h,.1)
        yield obs


def screen(short,long,lens,*,support=False):
    check_tracks(short,long)
    cases = {}
    gates = {k:MotionSupport(v) for k,(_,v) in SUPPORT.items()} if support else {}
    for f,left,right in zip(short,filtered(short,lens),filtered(long,lens),strict=True):
        combined = [interior(a,b,lens) for a,b in zip(left,right,strict=True)]
        guarded = {}
        for k,gate in gates.items():
            chosen = left if SUPPORT[k][0]=='short' else combined
            guarded[k] = [dict(o) for o in chosen]
            gate.step(guarded[k],f['t'])
        for i,(raw,a,b) in enumerate(zip(f['observations'],left,right,strict=True)):
            key = f['frame'],raw['track']
            if key in cases:
                raise ValueError('duplicate track')
            candidates = (raw,a,b,select(a,b),select(a,b,True),combined[i])
            cases[key] = {p:(r['visual_model'],r['metric'] is not None)
                          for p,r in zip(POLICIES,candidates,strict=True)}
            for k,obs in guarded.items():
                cases[key][k] = (obs[i]['visual_model'],obs[i]['metric'] is not None)
    return cases


def policies(support):
    return (*POLICIES,*SUPPORT) if support else POLICIES


def denominators(row,target,secondary):
    for role,total in [('target',target),('secondary',secondary)]:
        row[role+'_projected'] = total
        row[role+'_missed'] = total-row[role+'_observations']
        row[role+'_abstained'] = row[role+'_observations']-row[role+'_calls']


def study(short,long,*,support=False):
    clips = []
    totals = {}
    for item in trials([short]):
        a,p,c = item['key']
        validate(config(long,a,p),item['settings'],'outline')
        other = read(long/(f'{a}_{p}_{c}.json'))
        cases = screen(item['frames'],other,item['rec'].lenses[0],support=support)
        for row in counts(cases,item['links'],policies=policies(support)):
            policy = row.pop('margin')
            if support:
                denominators(row,item['counts']['target_projected'],item['counts']['secondary_projected'])
            totals.setdefault(policy,Counter()).update(row)
            clips.append(dict(actor=a,phase=p,coat=c,policy=policy,**row))
    return [dict(policy=k,**v) for k,v in totals.items()],clips


def check_weather(short,long):
    common = ('method','crop_mode','history_s','pair_mask','pair_head','opencv_threads')
    if (short.get('sweep')!='slow_search' or long.get('sweep')!='slow' or
            any(not short.get(k) or short[k]!=long.get(k) for k in common) or
            any(row.get(k)!='True' for k in ('recheck','startup_margin','retain','sustain','clutter_check')
                for row in (short,long)) or
            any(row.get(k) for row in (short,long) for k in ('frame_margin','min_msl_m',
                'outline_coverage','motion_support','release_policy','selective_fallback','residual_fallback',
                'demand_fallback'))):
        raise ValueError('expected matching unfiltered long-search weather runs')


def weather_study(short,long,*,support=False):
    clips,first,_ = manifest(short)
    other,second,_ = manifest(long)
    if clips!=other:
        raise ValueError('inconsistent weather recording sets')
    details = []
    totals = {}
    for clip,(group,actor,n) in sorted(clips.items()):
        check_weather(first[clip],second[clip])
        scene = reference_scene(STORE/clip)
        if actor!=scene[1]:
            raise ValueError('different target in saved replay')
        left,right = [read(d/(clip.replace('/','_')+'.json')) for d in (short,long)]
        verify_clock(scene[0].scene,left)
        if len(left)!=n:
            raise ValueError('incorrect frame count')
        cases = screen(left,right,scene[0].lenses[0],support=support)
        projected = {}
        _,links = associate(*scene,left,projected=projected)
        target = sum(ref==actor for i,ref in projected)
        for row in counts(cases,links,policies=policies(support)):
            policy = row.pop('margin')
            denominators(row,target,len(projected)-target)
            totals.setdefault((group,policy),Counter()).update(row)
            details.append(dict(group=group,clip=clip,policy=policy,**row))
    return [dict(group=g,policy=k,**v) for (g,k),v in totals.items()],details


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('short')
    p.add_argument('long')
    p.add_argument('--weather',action='store_true',help='compare audited development weather runs')
    p.add_argument('--support',action='store_true',help='compare recent resolved motion fractions')
    a = p.parse_args()
    dest = ROOT/a.name
    if dest.exists() or not all(k.isidentifier() for k in (a.name,a.short,a.long)):
        p.error('expected a new local output and two saved replays')
    totals,clips = (weather_study if a.weather else study)(ROOT/a.short,ROOT/a.long,support=a.support)
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(r.get('group','paint'),*(r[k] for k in ('policy','target_correct','target_wrong','secondary_correct',
                                'secondary_wrong','edge_calls','unexplained_calls')))


if __name__=='__main__':
    main()
