"""Compare two simultaneous crops to a wider analysis on the same development pixels."""
import argparse
from collections import Counter,defaultdict
from time import perf_counter

import numpy as np

from .fixed_audit import recordings
from .geometry import unit
from .score import table
from .view_support import support
from .weather_data import ROOT
from .weather_fleet import measure


RULES = ('raw','veto','confirm','fill')


def proposals(a,b):
    (wide,_,_),frames = a
    (detail,_,_),extras = b
    timings,observed = [],{}
    for f,g in zip(frames,extras,strict=True):
        start = perf_counter()
        rows = support(f,g,wide.lenses[0],detail.lenses[0])
        cost = 1000*(perf_counter()-start)
        both = sum(t[k] for t in (f,g) for k in ('compute_ms','filter_ms'))
        timings.append((cost,cost+both))
        for i,v in rows.items():
            key = f['frame'],i
            if key in observed:
                raise ValueError('duplicate observations')
            observed[key] = v
    return observed,timings


def audit_pair(a,b,observed):
    (wide,target,gt),_ = a
    rows,other = [],[]
    _,baseline = measure(*a,links_out=rows)
    measure(*b,links_out=other)
    refs = {(r['frame'],r['track']):r['reference'] for r in other}
    if set(observed)!={(r['frame'],r['track']) for r in rows}:
        raise ValueError('incomplete wide observations')
    counts = {rule:Counter() for rule in RULES}
    rays = defaultdict(list)
    for (frame,ref),(state,_) in baseline.items():
        role = 'target' if ref==target else 'secondary'
        for c in counts.values():
            c[role+'_n']+=1
            c[role+'_missed']+=int(state=='miss')
    for r in rows:
        f,ref = r['frame'],r['reference']
        obs = observed[f,r['track']]
        if obs['raw']!=r['visual']:
            raise ValueError('visual output changed')
        linked = obs['link'] is not None
        if linked:
            name = refs[f,obs['link']]
            status = 'unverified' if ref is None or name is None else 'same' if ref==name else 'mismatch'
            for c in counts.values():
                c['link_'+status]+=1
        if ref is None:
            for rule,c in counts.items():
                c[r['match']+'_calls']+=int(bool(obs[rule]))
            continue
        role = r['match']
        original,angle = baseline[f,ref]
        if linked:
            rays[role].append((angle,obs['ray'],gt[ref]['state'][f,:3]-wide.lenses[0].eye))
        for rule,c in counts.items():
            label = obs[rule]
            result = 'correct' if label==ref else 'withheld' if label is None else 'wrong'
            c[role+'_'+result]+=1
            c[role+'_lost_correct']+=int(original=='correct' and result!='correct')
            c[role+'_gained_correct']+=int(original!='correct' and result=='correct')
            c[role+'_removed_wrong']+=int(original=='wrong' and result!='wrong')
            c[role+'_added_wrong']+=int(original!='wrong' and result=='wrong')
    return counts,rays


def angles(samples):
    if not samples:
        return dict(linked=0,wide_deg95=None,mean_ray_deg95=None)
    raw,rays,actual = map(np.asarray,zip(*samples))
    cos = (unit(rays)*unit(actual)).sum(axis=1)
    avg = np.degrees(np.arccos(np.clip(cos,-1,1)))
    if not np.isfinite([raw,avg]).all():
        raise ValueError('invalid angles')
    return dict(linked=len(samples),wide_deg95=round(float(np.percentile(raw,95)),6),
                mean_ray_deg95=round(float(np.percentile(avg,95)),6))


def report(cases):
    all_counts = defaultdict(Counter)
    all_rays = defaultdict(list)
    costs = defaultdict(list)
    seen = set()
    for key,group in cases:
        if key in seen or set(group)!={'resize','center','fixed'}:
            raise ValueError('unexpected camera replay')
        seen.add(key)
        for mode in ('center','fixed'):
            a,b = group['resize'],group[mode]
            observed,timings = proposals(a,b)
            costs[mode].extend(timings)
            counts,rays = audit_pair(a,b,observed)
            for scope in (key,('all','all','all')):
                for rule,c in counts.items():
                    all_counts[mode,scope,rule].update(c)
                for role in ('target','secondary'):
                    all_rays[mode,scope,role].extend(rays[role])
    if not seen:
        raise ValueError('empty study')
    result,angular,timing = [],[],[]
    for (mode,(actor,phase,coat),rule),c in all_counts.items():
        for k in ('link_same','link_mismatch','link_unverified','edge_calls','unexplained_calls','duplicate_calls'):
            c[k]+=0
        for role in ('target','secondary'):
            for k in ('n','correct','wrong','withheld','missed','lost_correct','gained_correct','removed_wrong','added_wrong'):
                c[role+'_'+k]+=0
            if c[role+'_n']!=sum(c[role+'_'+k] for k in ('correct','wrong','withheld','missed')):
                raise ValueError('inconsistent outcomes')
        result.append(dict(mode=mode,actor=actor,phase=phase,coat=coat,rule=rule,**c))
    for (mode,(actor,phase,coat),role),samples in all_rays.items():
        angular.append(dict(mode=mode,actor=actor,phase=phase,coat=coat,role=role,**angles(samples)))
    for mode,data in costs.items():
        join,total = np.array(data).T
        timing.append(dict(mode=mode,frames=len(data),join_ms95=round(float(np.percentile(join,95)),5),
                           summed_ms50=round(float(np.median(total)),3),
                           summed_ms95=round(float(np.percentile(total,95)),3),
                           summed_over=int((total>1000/30).sum())))
    return dict(results=result,angles=angular,timing=timing)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source')
    p.add_argument('name')
    a = p.parse_args()
    dest = ROOT/a.name
    if not a.source.isidentifier() or not a.name.isidentifier() or dest.exists():
        p.error('use local names and a fresh output')
    rows = report(recordings(ROOT/a.source))
    dest.mkdir()
    for k,series in rows.items():
        table(dest/(k+'.csv'),series)
    for r in rows['results']:
        if r['actor']=='all':
            print(*(r[k] for k in ('mode','rule','target_correct','target_wrong','link_mismatch','link_unverified')))
