"""Locked two-eye replays with downstream frame loss and delayed visibility."""
import argparse
from collections import Counter
import csv
from pathlib import Path

import numpy as np

from .joint_pair import px, opening, lock, choose
from .stereo_opening_motion import motion
from .stereo_stream import causal

CASES=('intact','late_a','late_both','loss','gap_b','restart_a')
MODES=('fixed','retry','buffer','moving')


def treatment(camera,case,eye):
    """Post-tracker stress only. Indexed masks stay fixed if a slot is missing."""
    if case not in CASES or eye not in (0,1):
        raise ValueError('unknown replay condition')
    keep=np.random.default_rng(3680+eye).random(480)>=.20
    rows=[]
    last=-1
    for frame in camera[2]['samples']:
        s=frame['slot']
        if not last<s<480:
            raise ValueError('slots must be ordered, unique and in range')
        last=s
        if ((case=='late_a' and eye==0 and s<45)
                or (case=='late_both' and s<60)
                or (case=='gap_b' and eye==1 and 300<=s<324)
                or (case=='loss' and not keep[s])):
            continue
        items=frame['detections']
        if len({r['track'] for r in items})!=len(items):
            raise ValueError('duplicate identity in camera slot')
        if case=='restart_a' and eye==0 and s>=270:
            items=[dict(r,track=('restart',r['track'])) for r in items]
        rows.append(dict(slot=s,detections=items))
    return camera[0],[],dict(samples=rows)


def window(camera,start,end):
    samples=[s for s in camera[2]['samples'] if start<=s['slot']<end]
    return camera[0],[],dict(samples=samples)


def moving(a,b):
    """Exploratory fast-target selector. Ignore stationary and taxi-speed pairs."""
    counts=Counter()
    keys={r['track'] for s in a[2]['samples'] for r in s['detections']}
    for key in keys:
        left={s['slot']/30.:r for s in a[2]['samples'] for r in s['detections']
              if r['track']==key}
        right=px.matched((a[0],list(left.items()),{}),b)[1]
        for other,n in Counter(r['track'] for _,r in right).items():
            if n<24:
                continue
            rows=[(t,r) for t,r in right if r['track']==other]
            u=a[0].rays([left[t]['anchor_px'] for t,_ in rows])[0]
            v=b[0].rays([r['anchor_px'] for _,r in rows])[0]
            points=px.pair.intersect(a[0].eye,u,b[0].eye,v).midpoint
            pred=causal([t for t,_ in rows],points,59/30.)
            if pred is not None and np.linalg.norm(pred[1,:2])>=15.:
                counts[key,other]=n
    return choose(counts)


def acquire(a,b,mode):
    """Freeze the first successful pair. Return the first slot allowed for motion."""
    if mode not in MODES:
        raise ValueError('unknown acquisition mode')
    for end in range(60,61 if mode=='fixed' else 181,15):
        # opening uses absolute slot <60. Rebase both views by the same amount.
        def recent(camera):
            lens,_,meta=window(camera,end-60,end)
            return lens,[],dict(samples=[dict(s,slot=s['slot']-(end-60))
                                         for s in meta['samples']])
        selector=moving if mode=='moving' else opening
        key=selector(recent(a),recent(b))
        if key is not None:
            return end,key
    return None,None


def estimate(a,b,mode):
    end,key=acquire(a,b,mode)
    if end is None or mode in ('fixed','retry'):
        tracks=lock(window(a,end or 480,480),b,key)
        return end,tracks,motion(*tracks)
    # Reuse already observed rays for support. Never backdate an output.
    left=[(s['slot']/30.,r) for s in window(a,end-60,480)[2]['samples']
          for r in s['detections'] if r['track']==key[0]]
    first=a[0],left,{}
    pairs=[(t,r) for t,r in px.matched(first,b)[1] if r['track']==key[1]]
    linked=b[0],pairs,{}
    xyz,v,ok,spans=motion(first,linked)
    early=px.pair.replay.QUERIES<end/30.
    xyz[early]=v[early]=np.nan
    ok[early]=spans[early]=False
    return end,(first,linked),(xyz,v,ok,spans)


def audit(first,linked,fleet,start,actor,post):
    """Check both anchors against the fleet only after selection and fitting."""
    left=dict(first[1])
    a=first[0],[(t,left[t]) for t,_ in linked[1]],{}
    def same(key):
        return px.proximity(a,fleet,start,key)&px.proximity(linked,fleet,start,key)
    near=same(actor)
    others=np.zeros_like(near)
    if near.any():
        for key in fleet.at(np.array([start])):
            if key!=actor:
                others|=same(key)
    # Conservatively count confirmation of a different subject in both eyes.
    switches=others&~near&post&np.logical_or.accumulate(near&post)
    return near,int(switches.sum())


def evaluate(base,profile='auto'):
    shot,sky,take=base.name.split('_')
    original=[px.read(base/i,profile) for i in '01']
    if original[0][2]['profile']!=original[1][2]['profile']:
        raise ValueError('mixed detector profiles')
    frozen={}
    for case in CASES:
        a,b=[treatment(cam,case,i) for i,cam in enumerate(original)]
        for mode in MODES:
            frozen[case,mode]=estimate(a,b,mode)
    fleet,start,actor,pos,truth=px.reference(shot)
    along,right=px.pair.basis()
    draw=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    reports=[px.pair.reports(pos,start,draw,aged) for aged in (False,True)]
    for (case,mode),(end,(first,linked),(xyz,v,ok,spans)) in frozen.items():
        post=np.array([t>=(end or 480)/30. for t,_ in linked[1]],bool)
        near,other=audit(first,linked,fleet,start,actor,post)
        wrong=(spans&~near).any(axis=1)
        stats=px.pair.measure((xyz,v,ok,wrong),truth,along,right)
        batch=(xyz[None],v[None],ok[None],wrong[None])
        for aged,points in enumerate(reports):
            yield dict(shot=shot,sky=sky,take=take,profile=original[0][2]['profile'],
                       case=case,mode=mode,aged=aged,
                       lock_slot=end,paired=int(post.sum()),near=int(near[post].sum()),
                       other_after_target=other,**stats,**px.pair.score(batch,draw,points,along))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    args=p.parse_args()
    rows=[r for base in args.trials for r in evaluate(base)]
    with args.csv.open('x',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
