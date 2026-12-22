"""Replay the usable silhouette fraction for each track without consulting aircraft reports."""
import argparse
from collections import Counter,defaultdict

from .floor_study import weather
from .frame_study import counts
from .paint_fleet import trials
from .release import OutlineCoverage,ReleaseGuard
from .recheck import check_frame,check_floor
from .score import table
from .weather_data import ROOT

LEVELS = (None,.25,.4,.5,.75)
COMBINED = (None,'filters','ramp2','observed','half_rate')


def screen(frames,*,lens=None):
    combined = lens is not None
    gates = {v:OutlineCoverage(.5 if combined else v) for v in (COMBINED if combined else LEVELS)
             if v is not None}
    release = {v:ReleaseGuard(v) for v in gates if combined and v!='filters'}
    data = {}
    for f in frames:
        for o in f['observations']:
            key = f['frame'],o['track']
            if key in data:
                raise ValueError('duplicate observation')
            data[key] = {None:(o['visual_model'],o['metric'] is not None)}
        for level,gate in gates.items():
            sample = [dict(o) for o in f['observations']]
            if level in release:
                release[level].step(sample,f['t'])
            gate.step(sample,f['t'])
            for r in sample:
                if combined:
                    check_floor(r,0.)
                    check_frame(r,lens.w,lens.h,.1)
                data[f['frame'],r['track']][level] = r['visual_model'],r['metric'] is not None
    return data


def study(paint,wx,*,combined=False):
    clips = []
    totals = defaultdict(Counter)
    field = 'policy' if combined else 'coverage'
    def add(run,group,clip,frames,links,lens):
        data = screen(frames,lens=lens if combined else None)
        for row in counts(data,links,policies=COMBINED if combined else LEVELS):
            level = row.pop('margin')
            clips.append(dict(run=run,group=group,clip=clip,**{field:level},**row))
            totals[run,group,level].update(row)
    if paint:
        for item in trials(paint):
            add('+'.join(p.name for p in paint),'paint','_'.join(item['key']),item['frames'],item['links'],item['rec'].lenses[0])
    for folder in wx:
        for group,clip,frames,lens,links in weather(folder):
            add(folder.name,group,clip,frames,links,lens)
    return [dict(run=r,group=g,**{field:k},**v) for (r,g,k),v in totals.items()],clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--paint',nargs='+',default=[])
    p.add_argument('--weather',nargs='+',default=[])
    p.add_argument('--combined',action='store_true',help='compare startup rules with 50% outline coverage, 10% edge margin and a 0 m MSL floor')
    a = p.parse_args()
    dest = ROOT/a.name
    if (not a.paint and not a.weather or dest.exists() or len(set(a.weather))!=len(a.weather)
            or not all(k.isidentifier() for k in [a.name,*a.paint,*a.weather])):
        p.error('use a new output with local development runs')
    totals,clips = study([ROOT/k for k in a.paint],[ROOT/k for k in a.weather],combined=a.combined)
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(*(r[k] for k in ('run','group','policy' if a.combined else 'coverage','target_correct','target_wrong','secondary_correct',
                                'secondary_wrong','edge_calls','unexplained_calls')))


if __name__=='__main__':
    main()
