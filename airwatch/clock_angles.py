"""Break down fixed 1 Hz clock results by observed early angular motion."""
import argparse
import csv
from pathlib import Path

import numpy as np

from .alignment_report import aggregate,job


def angular_rate(t,rays):
    """Norm of a fitted sight-line derivative, in equivalent degrees per second."""
    keep=(t>=1.3)&(t<6.7)
    if keep.sum()<3 or np.ptp(t[keep])<2. or not np.isfinite(rays[keep]).all():
        raise ValueError('insufficient early optical support')
    dt=t[keep]-t[keep].mean()
    slope=(dt@rays[keep])/(dt@dt)
    return np.rad2deg(np.linalg.norm(slope)),int(keep.sum())


def strata(cache):
    # This is a retrospective grouping. The aircraft type is a reference label.
    fleet=job.base.Fleet()
    groups={}
    for index,name in enumerate(job.NAMES):
        if name not in job.base.VIEWS:
            continue
        if name.startswith('cross_'):
            raise ValueError('requires fixed optical recordings')
        _,_,frames,labels,actor,*_=job.base.draw(name,18000000,cache,fleet)
        t,rays,_=job.primary(frames,labels,actor)
        rate,n=angular_rate(t,rays)
        groups.setdefault((actor,round(float(rate),2)),[]).append((index,n))
    return groups


def summarize(count):
    if count.shape!=(3,len(job.FIELDS)) or not np.isfinite(count).all():
        raise ValueError('bad clock arms')
    def proportion(i,j):
        return round(float(count[i,j]/count[i,1]),6) if count[i,1] else None
    return dict(trials_per_arm=int(count[0,0]),control_n=int(count[0,1]),
                control_false=proportion(0,6),control_mae_m=proportion(0,3),
                plus_n=int(count[1,1]),plus_hit=proportion(1,7),minus_n=int(count[2,1]),
                minus_hit=proportion(2,7),wrong_track=int(count[:,2].sum()))


def rows(groups,counts,blocks):
    for (aircraft,rate),items in sorted(groups.items()):
        indices,support=zip(*items)
        series=counts[list(indices),:,job.SIZES.index(40)].sum(axis=0)
        for c,condition in enumerate(job.CASES):
            for m,method in enumerate(job.METHODS):
                yield dict(blocks=blocks,aircraft=aircraft,early_deg_s=rate,views=len(items),
                           min_support=min(support),max_support=max(support),
                           condition=condition,method=method,**summarize(series[c,:,m]))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('cache',type=Path)
    p.add_argument('study',type=Path)
    p.add_argument('csv',type=Path)
    p.add_argument('--blocks',type=int,default=2000)
    args=p.parse_args()
    out=list(rows(strata(args.cache),aggregate(args.study,args.blocks)[1],args.blocks))
    with args.csv.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
