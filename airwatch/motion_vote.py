"""Screen a second motion residual for uncertain silhouettes on the same tracks."""
import argparse
from collections import Counter

from .frame_study import counts
from .motion_delta import check_tracks
from .paint_fleet import trials
from .recordings import read
from .recheck import check_floor,check_frame,withhold
from .release import ReleaseGuard,OutlineCoverage
from .score import table
from .sensor_delta import config
from .sweep_delta import validate
from .weather_data import ROOT

POLICIES = (None,'short','long','fallback','consensus','interior')


def select(short,long,consensus=False):
    """Keep a complete accepted observation or withhold. Never combine pose and class sources."""
    if short['track']!=long['track']:
        raise ValueError('track mismatch')
    if short['candidate']!=long['candidate']:
        if not consensus:
            return short
        result = dict(short)
        withhold(result)
        result.pop('retained',None)
        result.pop('sustained',None)
        result['residual_conflict'] = True
        return result
    if short['visual_model'] or not long['visual_model']:
        return short
    if long['visual_model']!=short['candidate']:
        raise ValueError('inconsistent confirmation')
    return dict(long,residual_fallback=True)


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


def interior(short,long,lens):
    """Reserve the fallback for observations with room around the predicted box."""
    extra = dict(long)
    check_frame(extra,lens.w,lens.h,.25)
    return select(short,extra)


def screen(short,long,lens):
    check_tracks(short,long)
    cases = {}
    for f,left,right in zip(short,filtered(short,lens),filtered(long,lens),strict=True):
        for raw,a,b in zip(f['observations'],left,right,strict=True):
            key = f['frame'],raw['track']
            if key in cases:
                raise ValueError('duplicate track')
            candidates = (raw,a,b,select(a,b),select(a,b,True),interior(a,b,lens))
            cases[key] = {p:(r['visual_model'],r['metric'] is not None)
                          for p,r in zip(POLICIES,candidates,strict=True)}
    return cases


def study(short,long):
    clips = []
    totals = {}
    for item in trials([short]):
        a,p,c = item['key']
        validate(config(long,a,p),item['settings'],'outline')
        other = read(long/(f'{a}_{p}_{c}.json'))
        cases = screen(item['frames'],other,item['rec'].lenses[0])
        for row in counts(cases,item['links'],policies=POLICIES):
            policy = row.pop('margin')
            totals.setdefault(policy,Counter()).update(row)
            clips.append(dict(actor=a,phase=p,coat=c,policy=policy,**row))
    return [dict(policy=k,**v) for k,v in totals.items()],clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('short')
    p.add_argument('long')
    a = p.parse_args()
    dest = ROOT/a.name
    if dest.exists() or not all(k.isidentifier() for k in vars(a).values()):
        p.error('expected a new local output and two saved replays')
    totals,clips = study(ROOT/a.short,ROOT/a.long)
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(*(r[k] for k in ('policy','target_correct','target_wrong','secondary_correct',
                                'secondary_wrong','edge_calls','unexplained_calls')))


if __name__=='__main__':
    main()
