"""Replay the usable silhouette fraction for each track without consulting aircraft reports."""
import argparse
from collections import Counter,defaultdict

from .floor_study import weather
from .frame_study import counts
from .paint_fleet import trials
from .release import OutlineCoverage
from .score import table
from .weather_data import ROOT

LEVELS = (None,.25,.4,.5,.75)


def screen(frames):
    gates = {v:OutlineCoverage(v) for v in LEVELS if v is not None}
    data = {}
    for f in frames:
        for o in f['observations']:
            key = f['frame'],o['track']
            if key in data:
                raise ValueError('duplicate observation')
            data[key] = {None:(o['visual_model'],o['metric'] is not None)}
        for level,gate in gates.items():
            sample = [dict(o) for o in f['observations']]
            gate.step(sample,f['t'])
            for r in sample:
                data[f['frame'],r['track']][level] = r['visual_model'],r['metric'] is not None
    return data


def study(paint,wx):
    clips = []
    totals = defaultdict(Counter)
    def add(run,group,clip,frames,links):
        for row in counts(screen(frames),links,policies=LEVELS):
            level = row.pop('margin')
            clips.append(dict(run=run,group=group,clip=clip,coverage=level,**row))
            totals[run,group,level].update(row)
    if paint:
        for item in trials(paint):
            add('+'.join(p.name for p in paint),'paint','_'.join(item['key']),item['frames'],item['links'])
    for folder in wx:
        for group,clip,frames,_,links in weather(folder):
            add(folder.name,group,clip,frames,links)
    return [dict(run=r,group=g,coverage=k,**v) for (r,g,k),v in totals.items()],clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--paint',nargs='+',default=[])
    p.add_argument('--weather',nargs='+',default=[])
    a = p.parse_args()
    dest = ROOT/a.name
    if (not a.paint and not a.weather or dest.exists() or len(set(a.weather))!=len(a.weather)
            or not all(k.isidentifier() for k in [a.name,*a.paint,*a.weather])):
        p.error('use a new output with local development runs')
    totals,clips = study([ROOT/k for k in a.paint],[ROOT/k for k in a.weather])
    dest.mkdir(exist_ok=False)
    table(dest/'summary.csv',totals)
    table(dest/'clips.csv',clips)
    for r in totals:
        print(*(r[k] for k in ('run','group','coverage','target_correct','target_wrong','secondary_correct',
                                'secondary_wrong','edge_calls','unexplained_calls')))


if __name__=='__main__':
    main()
