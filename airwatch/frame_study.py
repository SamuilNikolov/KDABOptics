"""Screen a camera-boundary filter on saved full-resolution tracks and report collateral losses."""
import argparse
from collections import Counter

from .paint_fleet import trials
from .recheck import check_floor,check_frame
from .score import table
from .weather_data import ROOT

MARGINS = (None,0.,.1,.25)
ROLES = ('target','secondary','edge','unexplained','duplicate')


def screens(frames,width,height,*,policies=None):
    """Only image detections and sensor size participate in publication."""
    if policies is None:
        policies = {m:(None,m) for m in MARGINS}
    if policies.get(None)!=(None,None):
        raise ValueError('expected unfiltered control')
    data = {}
    for f in frames:
        for o in f['observations']:
            key = f['frame'],o['track']
            if key in data:
                raise ValueError('duplicate track')
            cases = {}
            for name,(floor,margin) in policies.items():
                r = dict(o)
                if floor is not None:
                    check_floor(r,floor)
                if margin is not None:
                    check_frame(r,width,height,margin)
                cases[name] = r['visual_model'],r['metric'] is not None
            data[key] = cases
    return data


def counts(data,links,*,policies=MARGINS):
    seen = set()
    totals = {m:Counter() for m in policies}
    for r in links:
        key = r['frame'],r['track']
        role = r['match']
        if key in seen or role not in ROLES or key not in data or data[key][None][0]!=r['visual']:
            raise ValueError('inconsistent association')
        seen.add(key)
        if data[key].keys()!=totals.keys():
            raise ValueError('inconsistent screen policies')
        for margin,(label,metric) in data[key].items():
            c = totals[margin]
            c[role+'_observations'] += 1
            c[role+'_metrics'] += int(metric)
            if label:
                c[role+'_calls'] += 1
                if role in ('target','secondary'):
                    c[role+('_correct' if label==r['reference'] else '_wrong')] += 1
    if seen!=data.keys():
        raise ValueError('missing track association')
    for margin,c in totals.items():
        row = dict(margin='off' if margin is None else margin)
        for role in ROLES:
            for suffix in ('observations','metrics','calls'):
                k = role+'_'+suffix
                row[k] = c[k]
            if role in ('target','secondary'):
                for suffix in ('correct','wrong'):
                    k = role+'_'+suffix
                    row[k] = c[k]
        yield row


def study(folders):
    clips = []
    totals = {}
    for item in trials(folders):
        a,p,coat = item['key']
        lens = item['rec'].lenses[0]
        data = screens(item['frames'],lens.w,lens.h)
        for row in counts(data,item['links']):
            margin = row.pop('margin')
            totals.setdefault(margin,Counter()).update(row)
            clips.append(dict(run=item['folder'].name,actor=a,phase=p,coat=coat,margin=margin,**row))
    return [dict(margin=m,**c) for m,c in totals.items()],clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    out = ROOT/a.name
    if out.exists() or not all(k.isidentifier() for k in [a.name,*a.runs]):
        p.error('use local replays and a new output')
    totals,clips = study([ROOT/k for k in a.runs])
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',[dict(runs='+'.join(a.runs),**r) for r in totals])
    table(out/'clips.csv',clips)
    for r in totals:
        print(r['margin'],r['target_correct'],r['secondary_correct'],r['edge_calls'],r['unexplained_calls'])


if __name__=='__main__':
    main()
