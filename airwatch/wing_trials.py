"""Independent light-twin span experiment. No report or circuit in the estimator."""
import argparse
from collections import deque
import csv
import json
from pathlib import Path

import cv2

import numpy as np

from . import pixel_audit as px
from .pixel_tracks import pixels
from .recordings import MODELS, SPAN
from .wing_extent import metric_crop, width


def scales(first,linked):
    """Convert pixel offsets using past stereo motion as the airframe axis."""
    a,rows,_=first
    b,matches,_=linked
    if not matches:
        return {}
    left=dict(rows)
    u=a.rays([left[t]['anchor_px'] for t,_ in matches])[0]
    v=b.rays([r['anchor_px'] for _,r in matches])[0]
    solution=px.pair.intersect(a.eye,u,b.eye,v)
    if not solution.valid.all():
        raise ValueError('inconsistent stereo support')
    xyz=solution.midpoint
    times=np.array([s for s,_ in matches])
    axis=np.zeros_like(xyz)
    for i,t in enumerate(times):
        j=np.searchsorted(times,t-1.2)
        if i-j<12 or times[i]-times[j]<.5:
            continue
        dt=times[j:i+1]-times[j:i+1].mean()
        vel=dt@xyz[j:i+1,:2]/(dt@dt)
        speed=np.linalg.norm(vel)
        if not 10.<speed<100.:
            continue
        axis[i,:2]=[vel[1]/speed,-vel[0]/speed]
    result={}
    for eye,(lens,detections) in enumerate(((a,left),(b,dict(matches)))):
        lateral=lens.project(xyz+.5*axis)[0]-lens.project(xyz-.5*axis)[0]
        rise=lens.project(xyz+[0.,0.,.5])[0]-lens.project(xyz-[0.,0.,.5])[0]
        for i,t in enumerate(times):
            w,h=abs(lateral[i,0]),abs(rise[i,1])
            if min(w,h)<4. or w<.9*h:
                continue
            row=detections[t]
            result[eye,round(t*30)]=row['center_px'],w,h,row['width_px']/w
    return result


def extract(base,first,linked):
    conversion=scales(first,linked)
    estimates=np.full((480,2,2),np.nan)
    for eye in (0,1):
        path=base/str(eye)
        meta=json.loads((path/'capture.json').read_text())
        for s,image in pixels(path,meta['frames']):
            if (eye,s) in conversion:
                center,w,h,box=conversion[eye,s]
                estimates[s,eye]=box,width(metric_crop(image,center,w,h))
    return estimates


TWINS=('DA42','DA62')
# Pre-specified 0.8 m combined allowance for fading thin tips, from the
# earlier DA62 takeoff. This is a simulator-specific calibration.
POLICIES={'visual':(None,0.,1.),'box':(0,0.,1.),'uncorrected':(1,0.,1.),
          'edge':(1,.8,1.),'minus2':(1,.8,.98),'plus2':(1,.8,1.02)}


def vote(a,b):
    labels={m for m in (a,b) if m is not None}
    return next(iter(labels)) if len(labels)==1 else None


def decide(data,labels,policy):
    """Per-slot decisions. No carry across B tracks, pairing gaps or opposing types."""
    col,offset,gain=POLICIES[policy]
    answer={}
    history=deque()
    for slot,(key,a,b) in sorted(labels.items()):
        current=vote(a,b)
        if policy=='visual':
            answer[slot]=current
            continue
        if history and (key!=history[-1][1] or slot-history[-1][0]>3):
            history.clear()
        while history and slot-history[0][0]>=24:
            history.popleft()
        history.append((slot,key,a,b))
        family={label for row in history for label in row[2:] if label is not None}
        # Conditional twin comparison. A contradictory family or absent
        # visual evidence forces abstention on this branch.
        answer[slot]=None
        if not family or not family.issubset(TWINS) or len(history)<12:
            continue
        values=data[[row[0] for row in history]]
        if not np.isfinite(values[-1,:,col]).all():
            continue
        good=np.isfinite(values[:,:,col]).all(axis=1)
        if good.sum()<12:
            continue
        widths=np.median(values[good,:,0],axis=0)
        if min(widths)<9. or max(widths)>20.:
            continue
        med=np.median(values[good,:,col],axis=0)*gain+offset
        if abs(med[0]-med[1])>.55:
            continue
        estimate=med.mean()
        for model in TWINS:
            if abs(estimate-SPAN[MODELS.index(model)])<=.45:
                answer[slot]=model
    return answer


def predict(base,profile='auto'):
    first,second=[px.read(base/i,profile) for i in '01']
    if first[2]['profile']!=second[2]['profile']:
        raise ValueError('mixed detector profiles')
    linked=px.matched(first,second)
    data=extract(base,first,linked)
    left=dict(first[1])
    labels={round(t*30):(o['track'],left[t]['model'],o['model']) for t,o in linked[1]}
    frozen={k:decide(data,labels,k) for k in POLICIES}
    return first,linked,data,frozen


def evaluate(base,profile='auto'):
    first,linked,data,frozen=predict(base,profile)
    shot,sky,take=base.name.split('_')
    fleet,start,actor=px.reference(shot)[:3]
    nearby=dict(zip([s for s,_ in first[1]],px.proximity(first,fleet,start,actor)))
    support={round(t*30):bool(nearby[t] and ok) for (t,_),ok in zip(
        linked[1],px.proximity(linked,fleet,start,actor),strict=True)}
    for mode,responses in frozen.items():
        used={s:m for s,m in responses.items() if m is not None}
        correct=sum(support[s] and m==actor for s,m in used.items())
        yield dict(shot=shot,sky=sky,take=take,profile=first[2]['profile'],mode=mode,
                   slots=480,paired=len(support),near=sum(support.values()),
                   measured=int(np.isfinite(data[:,:,1]).all(axis=1).sum()),
                   correct=correct,wrong=len(used)-correct,unpaired=480-len(support),
                   abstained=len(support)-len(used),first_slot=min(used,default=-1))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('trials',type=Path,nargs='+')
    p.add_argument('--profile',choices=('auto','guarded','bundled'),default='auto')
    args=p.parse_args()
    cv2.setNumThreads(1)
    rows=[]
    for base in args.trials:
        if any((x/'STOP').exists() for x in (base,base.parent.parent,base.parent.parent.parent)):
            raise InterruptedError('study stopped')
        rows.extend(evaluate(base,args.profile))
    with args.csv.open('x',newline='',encoding='utf8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    main()
