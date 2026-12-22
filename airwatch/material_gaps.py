"""Measure unbroken detection and decision losses in direct stepped replays."""
import argparse
import csv
from itertools import groupby,product
import json

import numpy as np

from .material_trials import AIRFRAMES,PASSES,COATS
from .weather_data import ROOT
from .score import table


def gaps(series,ticks,hz):
    """Only count bounded gaps when adjacent ticks have consecutive samples."""
    t = np.asarray(ticks,float)
    if len(t)!=len(series) or len(t)<2 or not np.isfinite(t).all() or not np.allclose(
            np.diff(t)*hz,1,atol=.0001,rtol=0):
        raise ValueError('expected one continuous contiguous grid')
    runs = [(state,len(list(group))) for state,group in groupby(series)]
    bounded = [n for state,n in runs[1:-1] if not state]
    # Tracker expires at dt >= .35. The span to the next hit includes one
    # additional interval beyond the number of exposures missed.
    return dict(missing=sum(n for state,n in runs if not state),
                startup=0 if runs[0][0] else runs[0][1],
                end=0 if runs[-1][0] or len(runs)==1 else runs[-1][1],
                bounded=sum(bounded),longest_bounded=max(bounded,default=0),
                within_track=sum(n for n in bounded if (n+1)/hz<.35),
                interruptions=len(bounded))


def report(rows,hz):
    clips = {}
    for r in rows:
        if r['found'] not in ('0','1','False','True'):
            raise ValueError('unknown detection flag')
        seen = r['found'] in ('1','True')
        if r['prediction'] and not seen:
            raise ValueError('decision without a detection')
        key = r['actor'],r['phase'],r['coat']
        clips.setdefault(key,[]).append((float(r['tick']),seen,bool(r['prediction'])))
    if set(clips)!=set(product(AIRFRAMES,PASSES,COATS)):
        raise ValueError('expected a complete four-pass evaluation')
    for (actor,phase,coat),values in sorted(clips.items()):
        t,found,called = zip(*sorted(values))
        for name,sequence in [('detection',found),('decision',called)]:
            yield dict(actor=actor,phase=phase,coat=coat,stage=name,ticks=len(t),
                       **gaps(sequence,t,hz))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('use a local experiment name')
    folder = ROOT/a.name
    params = json.loads((folder/'params.json').read_text(encoding='utf8'))
    if not params['stepped'] or params['clock']!='grid':
        p.error('use stepped, grid-clock recordings')
    with (folder/'ticks.csv').open(encoding='utf8') as f:
        rows = list(report(csv.DictReader(f),params['hz']))
    table(folder/'gaps.csv',rows)
    for stage in ('detection','decision'):
        sub = [r for r in rows if r['stage']==stage]
        print(stage,{k:sum(r[k] for r in sub) for k in ('missing','startup','end','bounded','within_track')})


if __name__=='__main__':
    main()
