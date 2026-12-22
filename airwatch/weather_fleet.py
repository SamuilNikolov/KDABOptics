"""Exposure-matched angular errors and geometric fleet coverage on development recordings."""
import argparse
from collections import Counter,defaultdict

import numpy as np

from .decision_timeline import rows
from .geometry import unit
from .recordings import STORE,read
from .score import table
from .secondary_delta import load
from .sensor_delta import angle_stats
from .sweep_delta import outcomes
from .track_audit import reference_scene,associate
from .weather_data import ROOT


def verify_clock(scene,frames):
    """Mirror score.assess skipping held or out-of-order scene exposures."""
    expected = []
    last = -1.
    for i,t in enumerate(scene):
        if not np.isfinite(t):
            raise ValueError('invalid recording time')
        if t>last:
            expected.append((i,t))
            last = t
    if not expected or expected!=[(f['frame'],f['t']) for f in frames]:
        raise ValueError('frame or time mismatch')


def measure(scene,frames,*,links_out=None):
    rec,target,gt = scene
    verify_clock(rec.scene,frames)
    projected = {}
    audit,links = associate(rec,target,gt,frames,projected=projected)
    if links_out is not None:
        links_out.extend(links)
    states = outcomes(projected,links)
    rays = {}
    for f in frames:
        for o in f['observations']:
            key = f['frame'],o['track']
            ray = np.asarray(o['ray_enu'],float)
            if key in rays or ray.shape!=(3,) or not np.isclose(np.linalg.norm(ray),1.,rtol=1e-6):
                raise ValueError('duplicate track or invalid ray')
            rays[key] = ray
    assigned = {(r['frame'],r['reference']):rays[r['frame'],r['track']]
                for r in links if r['reference'] is not None}
    errors = {}
    for ref in gt:
        keys = [k for k in assigned if k[1]==ref]
        if not keys:
            continue
        optical = unit(np.array([assigned[k] for k in keys]))
        actual = unit(gt[ref]['state'][[i for i,_ in keys],:3]-rec.lenses[0].eye)
        angles = np.degrees(np.arccos(np.clip(np.sum(optical*actual,axis=1),-1,1)))
        if not np.isfinite(angles).all():
            raise ValueError('invalid angular error')
        errors.update(zip(keys,angles))
    return audit,{k:(v,errors.get(k,np.nan)) for k,v in states.items()}


def summary(records):
    """Pool observations before evaluating percentiles. Rows share the same keys."""
    if not records or len({len(r) for r in records})!=1:
        raise ValueError('unaligned samples')
    series = [[a for state,a in r] for r in records]
    for samples,stats in zip(records,angle_stats(series),strict=True):
        c = Counter(s for s,a in samples)
        if (stats['found']+c['miss']!=len(samples) or
                any((s=='miss')!=np.isnan(a) for s,a in samples) or
                set(c)-{'miss','abstain','correct','wrong'}):
            raise ValueError('inconsistent association or angle')
        yield dict(projected=len(samples),missed=c['miss'],abstained=c['abstain'],
                   correct=c['correct'],wrong=c['wrong'],**stats)


def manifest(folder):
    clips,stored = load(folder)
    secondary = defaultdict(dict)
    for (clip,i,ref),state in stored.items():
        secondary[clip][i,ref] = state
    params = list(rows(folder,'summary.csv'))
    info = {r['clip']:r for r in params}
    if len(params)!=len(clips) or info.keys()!=clips.keys():
        raise ValueError('inconsistent summary')
    for clip,(_,actor,n) in clips.items():
        r = info[clip]
        if (actor!=r['actor'] or r['stride']!='1' or r['runway'] or r['normalized']!='False'
                or n!=int(r['timed_frames'])):
            raise ValueError('expected full-rate native visual replay')
    return clips,info,secondary


def compare(folders):
    metadata = [manifest(f) for f in folders]
    clips = metadata[0][0]
    if any(other!=clips for other,_,_ in metadata):
        raise ValueError('inconsistent clip sets')
    samples = defaultdict(lambda:[[] for _ in folders])
    timings = []
    for clip,(group,actor,n) in sorted(clips.items()):
        scene = reference_scene(STORE/clip)
        rec = scene[0]
        if actor!=scene[1]:
            raise ValueError('unexpected primary')
        w,h = rec.lenses[0].w,rec.lenses[0].h
        expected = None
        for j,folder in enumerate(folders):
            data = read(folder/(clip.replace('/','_')+'.json'))
            audit,values = measure(scene,data)
            if expected is None:
                expected = values.keys()
            if len(data)!=n or values.keys()!=expected:
                raise ValueError('projection mismatch')
            for (i,ref),v in sorted(values.items()):
                role = 'target' if actor==ref else 'secondary'
                for level,name in [('group','all'),('clip',clip),('aircraft',ref)]:
                    samples[level,name,group,w,h,role][j].append(v)
            r = metadata[j][1][clip]
            associated = {k:state for k,(state,_) in values.items() if k[1]!=actor and state!='miss'}
            if associated!=metadata[j][2][clip]:
                raise ValueError('saved secondary associations disagree with replay')
            if (sum(ref==actor for _,ref in values)!=int(r['frames']) or
                    any(audit[key]!=int(r[field]) for key,field in
                        [('target','found'),('target_calls','visual_identified'),('target_correct','visual_correct')])):
                raise ValueError('primary associations disagree with summary')
            timings.append(dict(run=folder.name,clip=clip,group=group,width=w,height=h,
                                timed_frames=n,over_30hz_budget=r['over_30hz_budget'],
                                ms50=r['ms50'],ms95=r['ms95'],ms99=r['ms99'],
                                **{k:audit[k] for k in ('edge_calls','unexplained_calls','duplicate_calls',
                                                       'identity_changes')}))
    results = defaultdict(list)
    for (level,name,group,w,h,role),batch in sorted(samples.items()):
        for folder,row in zip(folders,summary(batch),strict=True):
            results[level].append(dict(run=folder.name,group=group,width=w,height=h,
                                       scope=name,role=role,**row))
    return dict(results,timing=timings)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    dest = ROOT/a.name
    if dest.exists() or len(set(a.runs))!=len(a.runs) or not all(k.isidentifier() for k in [a.name,*a.runs]):
        p.error('use distinct local runs and a fresh output')
    results = compare([ROOT/k for k in a.runs])
    dest.mkdir(exist_ok=False)
    for key,records in results.items():
        table(dest/(key+'.csv'),records)
    for r in results['group']:
        print(*(r[k] for k in ('run','group','role','projected','found','correct','wrong','paired','paired_deg95')))


if __name__=='__main__':
    main()
