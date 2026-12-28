"""Audit per-report optical age spans without radio-based candidate selection."""
import argparse
from collections import Counter,defaultdict
import csv
import json
from pathlib import Path

import numpy as np

from .association_streams import streams,px
from .live_delivery import select_motion
from .live_group import GroupTracker
from .live_group_audit import replay
from .optical_age_span import compare_epoch


def sequential(base):
    a,b=(px.read(base/i) for i in '01')
    group=GroupTracker(a[0],b[0])
    traces={}
    def index(data):
        slots={r['slot']:r['detections'] for r in data['samples']}
        if len(slots)!=len(data['samples']):
            raise ValueError('duplicate exposure')
        return slots
    left,right=index(a[2]),index(b[2])
    for s in sorted(left.keys()&right.keys()):
        for row in group.step(s,left[s],right[s]):
            traces.setdefault(row['key'],{})[s]=row
    return group,traces


def observations(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete pair')
    shot,sky,_=base.name.split('_')
    timing=None
    if (base/'live.json').is_file():
        data=json.loads((base/'live.json').read_text())
        group,traces=replay(data)
        timing=data['timing']
    else:
        group,traces=sequential(base)
    key,end=select_motion(traces)
    fleet,start,actor,pos,_=px.reference(shot)
    def audit(_,obj):
        def good(i):
            rows=[(s/30.,r[i]) for s,*r in obj.matches]
            return px.proximity((group.lenses[i],rows,{}),fleet,start,actor)
        return good(0)&good(1)
    # Prevent an early pre-designation fit from being held across acquisition.
    if key is not None:
        traces[key]={s:r for s,r in traces[key].items() if s>=end}
    x,bad=streams(group,traces,audit,timing)
    q=px.pair.replay.QUERIES
    col=list(group.tracks).index(key) if key is not None else None
    for t in range(3,15):
        j=int(np.argmin(abs(q-t)))
        fit=None
        wrong=False
        if col is not None and np.isfinite(x[j,col]).all():
            fit=x[j,col]
            wrong=bool(bad[j,col])
        reference=pos(start+np.array([t,t-.60]))
        yield ('live' if timing is not None else 'sequential',shot,sky),t,fit,wrong,reference


def score(fit,wrong,t,report,axis):
    counts=Counter(scheduled=1)
    if fit is None:
        counts.update(missing=1)
    elif wrong:
        counts.update(unsupported=1)
    else:
        w=compare_epoch(t,*fit,report,axis)
        counts.update(supported=1,raw_outside=int(abs(w.gap)>20.),
                      ahead=int(w.lower>20.),behind=int(w.upper< -20.),
                      within=int(w.lower>=-20. and w.upper<=20.),
                      straddles=int(w.overlaps() and (w.lower< -20. or w.upper>20.)))
    return counts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('pairs',type=Path,nargs='+')
    a=p.parse_args()
    if a.output.exists() or len(set(b.resolve() for b in a.pairs))!=len(a.pairs):
        p.error('choose new output and distinct inputs')
    stats=defaultdict(Counter)
    axis=px.pair.basis()[0]
    for base in a.pairs:
        for key,t,fit,wrong,(current,stale) in observations(base):
            for name,point in [('fresh',current),('late600',stale),
                               ('behind40',current-40.*axis),('behind120',current-120.*axis),
                               ('ahead40',current+40.*axis),('ahead120',current+120.*axis)]:
                stats[key+(name,)].update(score(fit,wrong,t,point,axis))
    fields='scheduled missing unsupported supported raw_outside ahead behind within straddles'.split()
    with a.output.open('x',newline='') as output:
        w=csv.writer(output,lineterminator='\n')
        w.writerow(['capture','shot','sky','case',*fields])
        for key,c in sorted(stats.items()):
            if (c['scheduled']!=c['missing']+c['unsupported']+c['supported']
                    or c['supported']!=sum(c[k] for k in fields[-4:])):
                raise ValueError('inconsistent audit')
            w.writerow([*key,*(c[k] for k in fields)])


if __name__=='__main__':
    main()
