"""Match sparse and full second silhouettes at identical bearings, including withheld calls."""
import argparse
from collections import Counter,defaultdict

from .decision_timeline import rows
from .frame_study import counts
from .motion_delta import check_tracks
from .motion_vote import screen,check_weather,denominators
from .paint_fleet import trials
from .sweep_delta import outcomes,validate
from .recordings import read,STORE
from .score import table
from .sensor_delta import config
from .track_audit import reference_scene,associate
from .weather_data import ROOT
from .weather_fleet import manifest,verify_clock

SETTINGS = dict(release_policy='half_rate',outline_coverage=.5,motion_support=.5,
                min_msl_m=0.,frame_margin=.1,demand_fallback=True)
MODES = (None,'short_50','interior_50','demand','demand_no_sustain')


def conditions(a,b,*,weather=False):
    other = dict(b)
    for k,v in SETTINGS.items():
        if other.pop(k,None)!=(str(v) if weather else v):
            raise ValueError('unexpected release configuration')
    if weather:
        # Old weather scores identify the secondary pair by hash. Primary weights
        # require the source experiment log. Also verify every detection and ray.
        keys = ('actor','clip','method','sweep','crop_mode','history_s','stride','normalized',
                'pair_mask','pair_head','opencv_threads','recheck','startup_margin','retain',
                'sustain','clutter_check','motion_scale','selective_fallback','residual_fallback','guard_demand')
        if any(other.get(k)!=a.get(k) for k in keys):
            raise ValueError('inconsistent weather replay settings')
    elif other!=a:
        raise ValueError('different paint model or settings')


def compare(left,right,demand,lens,actor,projected,links):
    check_tracks(left,demand)
    outcomes(projected,links)
    if any((r['reference']==actor)!=(r['match']=='target') for r in links):
        raise ValueError('incorrect primary assignment')
    cases = screen(left,right,lens,support=True)
    events = {}
    for f in demand:
        for o in f['observations']:
            k = f['frame'],o['track']
            if k in events or not 0<=o['motion_support']<=1:
                raise ValueError('invalid demand observation')
            if o['motion_support']<.5 and (o['visual_model'] or o['metric'] is not None):
                raise ValueError('unresolved motion was published')
            events[k] = {m:cases[k][m] for m in MODES[:3]}
            events[k]['demand'] = o['visual_model'],o['metric'] is not None
            # A sparse sample history can cross the sustained threshold when
            # both full-rate residuals abstain. Screen withholding only that output.
            blocked = o.get('residual_fallback') and o.get('sustained')
            events[k]['demand_no_sustain'] = (None,False) if blocked else events[k]['demand']
    result = []
    n = sum(ref==actor for i,ref in projected)
    changed = []
    for row in counts(events,links,policies=MODES):
        mode = row.pop('margin')
        if mode=='off':
            continue
        denominators(row,n,len(projected)-n)
        diff = Counter()
        for r in links:
            k = r['frame'],r['track']
            before,after = events[k]['interior_50'],events[k][mode]
            if before==after:
                continue
            role,ref = r['match'],r['reference']
            diff['metric_changes'] += before[1]!=after[1]
            if before[0]!=after[0] and role in ('target','secondary'):
                diff[role+'_gained'] += after[0]==ref
                diff[role+'_lost'] += before[0]==ref
            changed.append(dict(mode=mode,frame=k[0],track=k[1],role=role,reference=ref,
                                full=before[0],alternative=after[0],full_metric=before[1],alternative_metric=after[1]))
        for role in ('target','secondary'):
            for suffix in ('_gained','_lost'):
                row[role+suffix] = diff[role+suffix]
        result.append(dict(mode=mode,metric_changes=diff['metric_changes'],**row))
    return result,changed


def weather(short,long,demand):
    clips,a,_ = manifest(short)
    other,b,_ = manifest(long)
    actual,c,_ = manifest(demand)
    if clips!=other or clips!=actual:
        raise ValueError('weather sets differ')
    for clip,(group,actor,n) in sorted(clips.items()):
        check_weather(a[clip],b[clip])
        conditions(a[clip],c[clip],weather=True)
        scene = reference_scene(STORE/clip)
        left,right,trial = [read(d/(clip.replace('/','_')+'.json')) for d in (short,long,demand)]
        verify_clock(scene[0].scene,left)
        if len(left)!=n or actor!=scene[1]:
            raise ValueError('wrong exposure count or target')
        projected = {}
        _,links = associate(*scene,left,projected=projected)
        yield group,clip,c[clip],compare(left,right,trial,scene[0].lenses[0],actor,projected,links)


def paint(short,long,demand):
    saved = list(rows(demand,'matched.csv'))
    timing = {(r['actor'],r['phase'],r['coat']):r for r in saved}
    if len(timing)!=20 or len(saved)!=20 or any(int(r['timed_frames'])!=540 for r in saved):
        raise ValueError('expected all paint timing records')
    for item in trials([short]):
        a,p,c = item['key']
        validate(config(long,a,p),item['settings'],'outline')
        settings = config(demand,a,p)
        if settings[1:]!=item['settings'][1:]:
            raise ValueError('different camera settings')
        conditions(item['settings'][0],settings[0])
        clip = '_'.join(item['key'])
        right,trial = [read(d/(clip+'.json')) for d in (long,demand)]
        yield 'paint',clip,timing[item['key']],compare(item['frames'],right,trial,item['rec'].lenses[0],
                                                      a,item['projected'],item['links'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('short')
    p.add_argument('long')
    p.add_argument('demand')
    p.add_argument('--weather',action='store_true')
    a = p.parse_args()
    names = (a.name,a.short,a.long,a.demand)
    if len(set(names))!=4 or not all(k.isidentifier() for k in names) or (ROOT/a.name).exists():
        p.error('expected distinct local runs and a fresh output name')
    totals = defaultdict(Counter)
    clips,changes,timing = [],[],[]
    for group,clip,performance,(records,changed) in (weather if a.weather else paint)(*(ROOT/k for k in names[1:])):
        for record in records:
            mode = record.pop('mode')
            totals[group,mode].update(record)
            clips.append(dict(group=group,clip=clip,mode=mode,**record))
        changes.extend(dict(group=group,clip=clip,**r) for r in changed)
        timing.append(dict(group=group,clip=clip,**{k:performance[k] for k in
                           ('backup_samples','timed_frames','over_30hz_budget','ms50','ms95','ms99')}))
    dest = ROOT/a.name
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',[dict(group=g,mode=m,**v) for (g,m),v in totals.items()])
    table(dest/'clips.csv',clips)
    table(dest/'timing.csv',timing)
    if changes:
        table(dest/'changes.csv',changes)
    for (group,mode),v in totals.items():
        print(group,mode,*(v[k] for k in ('target_correct','target_wrong','secondary_correct',
                                        'secondary_wrong','edge_calls','unexplained_calls','duplicate_calls')))


if __name__=='__main__':
    main()
