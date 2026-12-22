"""Verify the guarded on-demand publisher against saved development decisions."""
import argparse
from collections import Counter,defaultdict
import json
from math import isfinite

import numpy as np

from .decision_timeline import rows
from .recordings import read
from .release import guard_demand
from .score import table
from .weather_data import ROOT
from .weather_fleet import manifest


def verify(frames,runtime):
    costs = []
    observations = changes = 0
    for source,actual in zip(frames,runtime,strict=True):
        if (source['frame']!=actual['serial'] or source['t']!=actual['t'] or actual['epoch']!=1
                or not isfinite(actual['compute_ms']) or actual['compute_ms']<0):
            raise ValueError('guarded runtime and source must have the same clock and camera')
        costs.append(actual['compute_ms'])
        for a,b in zip(source['observations'],actual['observations'],strict=True):
            observations += 1
            if guard_demand(a)!=b:
                raise ValueError(f"guarded observation mismatch at frame {source['frame']} track {a['track']}")
            changes += int(bool(b.get('demand_withheld')))
    if not costs:
        raise ValueError('expected a complete replay')
    return dict(frames=len(costs),observations=observations,withheld=changes,
                over_budget=sum(ms>1000/30 for ms in costs),ms50=float(np.median(costs)),
                ms95=round(float(np.percentile(costs,95)),5))


def audit(frames,links):
    seen = set()
    totals,changes = Counter(),[]
    for f in frames:
        for original in f['observations']:
            key = f['frame'],original['track']
            if key in seen or key not in links or original.get('demand_withheld'):
                raise ValueError('unexpected input track')
            seen.add(key)
            result = guard_demand(original)
            row = links[key]
            if (original['visual_model'] or '')!=row['visual'] or original['model']!=original['visual_model']:
                raise ValueError('input association does not match label')
            ref,role = row['reference'],row['match']
            totals['observations'] += 1
            if role in ('target','secondary'):
                totals[role+'_observations'] += 1
            if result.get('demand_withheld'):
                if not original['visual_model'] or result['metric'] or result['attitude'] or result['visual_model']:
                    raise ValueError('inconsistent suppression')
                changes.append(dict(frame=key[0],track=key[1],role=role,reference=ref,
                                    previous=original['visual_model'],score=round(original['score'],6),
                                    metric_removed=original['metric'] is not None))
            if result['visual_model']:
                if role in ('target','secondary'):
                    totals[role+('_correct' if ref==result['visual_model'] else '_wrong')] += 1
                else:
                    totals['unassigned'] += 1
    if seen!=links.keys():
        raise ValueError('absent observations')
    return totals,changes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('source')
    p.add_argument('--verify-clip',required=True)
    p.add_argument('--runtime',required=True,help='JSONL file stem in the source folder')
    a = p.parse_args()
    source,dest = ROOT/a.source,ROOT/a.name
    if not all(k.isidentifier() for k in (a.source,a.name,a.runtime)) or dest.exists():
        p.error('expected local identifiers and a new destination')
    clips,settings,_ = manifest(source)
    if a.verify_clip not in clips:
        p.error('choose a recorded development clip')
    links = defaultdict(dict)
    for row in rows(source,'associations.csv'):
        key = int(row['frame']),int(row['track'])
        batch = links[row['clip']]
        if key in batch:
            raise ValueError('duplicate association')
        batch[key] = row
    if links.keys()!=clips.keys():
        raise ValueError('different clip sets')
    details,changes = [],[]
    for clip,(group,actor,n) in sorted(clips.items()):
        spec = settings[clip]
        if spec.get('demand_fallback')!='True' or spec.get('guard_demand') or spec.get('sustain')!='True':
            raise ValueError('expected an unguarded on-demand run with sustained margins')
        data = read(source/(clip.replace('/','_')+'.json'))
        if len(data)!=n:
            raise ValueError('incomplete saved replay')
        if clip==a.verify_clip:
            with (source/(a.runtime+'.jsonl')).open(encoding='utf8') as f:
                runtime = dict(clip=clip,**verify(data,(json.loads(s) for s in f)))
        totals,events = audit(data,links[clip])
        changes.extend(dict(clip=clip,**r) for r in events)
        details.append(dict(group=group,clip=clip,withheld=len(events),
                            **{k:totals[k] for k in ('observations','target_observations','target_correct',
                               'target_wrong','secondary_observations','secondary_correct','secondary_wrong',
                               'unassigned')}))
    dest.mkdir(exist_ok=False)
    table(dest/'clips.csv',details)
    table(dest/'runtime.csv',[runtime])
    if changes:
        table(dest/'changes.csv',changes)
    print(runtime)
    print('Saved observations',sum(r['observations'] for r in details),'withheld',len(changes))


if __name__=='__main__':
    main()
