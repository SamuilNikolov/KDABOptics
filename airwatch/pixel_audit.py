"""Development audit of independently tracked, sequential Unreal camera passes."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from flight import Fleet
from optics import lens_from_record
from . import pair_trials as pair
from .pixel_capture import SHOTS
from .pixel_tracks import select
from .pixel_fit import synchronized

CASES=('anchor','center','late100','late250','yaw020','yaw080','other')
ACTORS={'arrival':'A320neo','raised':'A320neo','climb':'DA62',
        'departure':'A320neo','elevated':'A320neo','twin42':'DA42',
        'twin62':'DA62','jet739':'B739','trainer':'C172P','roll42':'DA42',
        'crossing':'B739'}


def read(base,profile='auto'):
    data=json.loads((base/(profile+'.json')).read_text())
    lens=lens_from_record(data,0,True)
    key=select(data['samples'])
    if key!=data['selected']:
        raise ValueError('selection changed')
    rows=[(s['slot']/30.,r) for s in data['samples'] for r in s['detections']
          if r['track']==key]
    return lens,rows,data


def grid(lens,rows,case):
    """No reference position, runway or report is supplied here."""
    if len(rows)<8:
        return (np.tile(lens.R[0],(len(pair.GRID),1)),np.zeros(len(pair.GRID),bool))
    t=np.array([s for s,_ in rows])
    if np.any(np.diff(t)<=0):
        raise ValueError('duplicate or unordered time')
    delay={'late100':.10,'late250':.25}.get(case,0.)
    field='center_px' if case=='center' else 'anchor_px'
    rays,inside=lens.rays([r[field] for _,r in rows])
    yaw=np.deg2rad({'yaw020':.02,'yaw080':.08}.get(case,0.))
    c,s=np.cos(yaw),np.sin(yaw)
    rays=rays@np.array([[c,-s,0.],[s,c,0.],[0.,0.,1.]])
    if case=='other':
        # Wrong direction in camera B during the late comparison.
        # Swap the time order there, retaining the original sampling grid.
        idx=np.flatnonzero(t>=8.)
        rays[idx]=rays[idx[::-1]]
        inside[idx]=inside[idx[::-1]]
    out,keep,outside=pair.observations(t+delay,rays,inside)
    return out,keep&~outside


def estimate(first,second,case='anchor'):
    if case not in CASES:
        raise ValueError('unknown treatment')
    a,b=first[0].eye,second[0].eye
    u,ka=grid(*first[:2],'center' if case=='center' else 'anchor')
    v,kb=grid(*second[:2],case)
    # The stress uses a known mismatched time order. This flag is audit-only.
    return pair.series(a,u,ka&kb,(pair.GRID>=8.)&(case=='other'),b,v[None])


def matched(first,second):
    """Keep only unique, simultaneous, geometrically compatible B detections.

    Primary camera A stays frozen. No labels, expected path, class sizes,
    aircraft identities or report information take part in pairing.
    """
    a,left,_=first
    b,_,meta=second
    primary={round(t*30):r for t,r in left}
    candidates=[(frame['slot'],primary[frame['slot']],r) for frame in meta['samples']
                if frame['slot'] in primary for r in frame['detections']]
    if not candidates:
        return b,[],meta
    slot,l,r=zip(*candidates)
    u,ins_a=a.rays([o['anchor_px'] for o in l])
    v,ins_b=b.rays([o['anchor_px'] for o in r])
    solution=pair.intersect(a.eye,u,b.eye,v)
    # Compare transverse extent at the estimated depth in metres.
    def extent(lens,rows):
        depth=np.linalg.norm(solution.midpoint-lens.eye,axis=1)
        return depth*np.array([o['width_px'] for o in rows])/lens.f
    wa,wb=extent(a,l),extent(b,r)
    valid=ins_a&ins_b&solution.valid&(np.minimum(wa,wb)>.65*np.maximum(wa,wb))
    counts=np.bincount(np.asarray(slot)[valid],minlength=480)
    return b,[(s/30.,o) for s,o,ok in zip(slot,r,valid) if ok and counts[s]==1],meta


def proximity(track,truth,start,actor):
    lens,rows,_=track
    if not rows:
        return np.zeros(0,bool)
    t=start+np.array([s for s,_ in rows])
    xy=np.array([r['anchor_px'] for _,r in rows])
    width=np.array([r['width_px'] for _,r in rows])
    distance={}
    for key,p in truth.at(t).items():
        q,ok=lens.project(p[:,:3])
        distance[key]=np.where(ok,np.linalg.norm(q-xy,axis=1),np.inf)
    d=distance[actor]
    return (d<np.maximum(8.,width*.5)) & (d==np.min(list(distance.values()),axis=0))


def suspect(track,truth,start,actor,case):
    # Post-fit audit only. Preserve the optical solution even on an outlier.
    if len(track[1])<8:
        return np.zeros(len(pair.GRID),bool)
    delay={'late100':.10,'late250':.25}.get(case,0.)
    t=np.asarray([s for s,_ in track[1]])+delay
    flags=proximity(track,truth,start,actor)
    hi=np.searchsorted(t,pair.GRID).clip(1,len(t)-1)
    return ~(flags[hi]&flags[hi-1])


def audit(track,truth,start,actor):
    _,rows,data=track
    flags=proximity(track,truth,start,actor)
    return dict(frames=len(data['samples']),tracked=len(rows),near=int(np.sum(flags)),
                labeled=sum(r['model'] is not None for _,r in rows),
                correct=sum(r['model']==actor for _,r in rows),
                ms=round(float(np.mean([r['cost_ms'] for r in data['samples']])),3))


def reference(shot):
    fleet=Fleet()
    start=SHOTS[shot][0]
    actor=ACTORS[shot]
    def pos(t):
        return fleet.at(t)[actor][:,:3]
    q=start+pair.replay.QUERIES
    return fleet,start,actor,pos,(pos(q),(pos(q+.05)-pos(q-.05))/.1)


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    tracks=[read(base/i,profile) for i in '01']
    if tracks[0][2]['profile']!=tracks[1][2]['profile']:
        raise ValueError('mixed tracker versions')
    along,right=pair.basis()
    fitted={c:estimate(*tracks,c) for c in CASES}
    linked=matched(*tracks)
    fitted['linked']=estimate(tracks[0],linked)
    sparse={name:synchronized(tracks[0],linked,pair.replay.QUERIES,guard=guard)
            for name,guard in (('sparse',False),('guard',True))}
    fleet,start,actor,pos,truth=reference(shot)
    keep=dict(zip([s for s,_ in tracks[0][1]],proximity(tracks[0],fleet,start,actor)))
    nearby=proximity(linked,fleet,start,actor)&np.array([keep[s] for s,_ in linked[1]],bool)
    for name,(p,v,ok,spans) in sparse.items():
        fitted[name]=(p[None],v[None],ok[None],(spans&~nearby).any(-1)[None])
    draw=pair.replay.randomize(actor,'development')
    for case,est in fitted.items():
        second=linked if case in ('linked','sparse','guard') else tracks[1]
        views={i+'_'+k:v for i,track in zip('ab',[tracks[0],second])
               for k,v in audit(track,fleet,start,actor).items()}
        if case not in sparse:
            flagged=suspect(tracks[0],fleet,start,actor,'anchor')|suspect(second,fleet,start,actor,case)
            u,ka=grid(*tracks[0][:2],'center' if case=='center' else 'anchor')
            v,kb=grid(*second[:2],case)
            valid=ka&kb&pair.intersect(tracks[0][0].eye,u,second[0].eye,v).valid
            audit_mask=np.lib.stride_tricks.sliding_window_view(
                flagged&valid,2*pair.RADIUS+1).any(-1)
            est=(*est[:3],est[3]|audit_mask)
        stats=pair.measure(est,truth,along,right)
        for aged in (False,True):
            reports=pair.reports(pos,start,draw,aged)
            yield dict(scene=shot,sky=sky,take=take,profile=tracks[0][2]['profile'],
                       case=case,aged=int(aged),**views,**stats,
                       **pair.score(est,draw,reports,along))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv',type=Path)
    parser.add_argument('trials',type=Path,nargs='+')
    parser.add_argument('--profile',default='auto',choices=('auto','guarded','bundled'))
    args=parser.parse_args()
    rows=[row for path in args.trials for row in evaluate(path,args.profile)]
    with args.csv.open('x',newline='',encoding='utf8') as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    main()
