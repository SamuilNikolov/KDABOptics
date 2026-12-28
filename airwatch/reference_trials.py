"""Test background-only registration across the stored two-camera runs."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from optics import lens_from_record
from .camera_geometry_replay import prepare,score
from . import reference_transfer,skyline_transfer
from .reference_transfer import resized

TEMPLATES={'roll42':'roll42_high-noon_1','trainer':'trainer_sunset_1'}
CHANGES={'repeat':(0.,0.,0.,1.),'in':(.18,-.05,.25,1.08),'out':(-.18,.05,-.25,.92)}


def load(base,slot):
    frame=min(base.glob('pair-*.jpg'),key=lambda p:abs(int(p.stem.split('-')[1])-slot))
    if abs(int(frame.stem.split('-')[1])-slot)>2:
        raise ValueError('missing calibration exposure')
    img=cv2.imdecode(np.frombuffer(frame.read_bytes(),np.uint8),cv2.IMREAD_GRAYSCALE)
    data=json.loads((base/'live.json').read_text())
    meta=dict(edge=data['summary']['edge'],cameras=data['cameras'])
    cam=lens_from_record(meta,1,True)
    if img.shape!=(cam.h,2*cam.w):
        raise ValueError('unexpected pair size')
    return img[:,cam.w:],cam


def projection(lens):
    u,v=lens.center
    return np.array([[u,lens.f,0.],[v,0.,-lens.f],[1.,0.,0.]])@lens.R


def motion(lens,kind):
    """Generate a known pinhole homography for the test harness only."""
    h,p,r,scale=CHANGES[kind]
    from scipy.spatial.transform import Rotation
    m=Rotation.from_rotvec(np.deg2rad([r,-p,h])).as_matrix()
    new=resized(lens,(lens.w,lens.h))
    new.R=m@lens.R
    new.f*=scale
    return projection(new)@np.linalg.inv(projection(lens))


def change_pixels(obs,H):
    times,uv,epochs=obs
    changed=uv.copy()
    changed[1]=cv2.perspectiveTransform(uv[1,None,:,:].astype(float),H)[0]
    # Include only camera states after the target registration exposure.
    return times,changed,[r for r in epochs if r[0]>=6]


def trial(base,calibration,features,method=reference_transfer):
    shot,sky,_=base.name.split('_')
    image,actual=load(base,90)
    data=prepare(base)
    initial=resized(calibration,(actual.w,actual.h))
    for kind in CHANGES:
        H=motion(actual,kind)
        moved=cv2.warpPerspective(image,H,(actual.w,actual.h),flags=cv2.INTER_LINEAR)
        then=perf_counter()
        out,(points,seen)=method.transfer(calibration,features,method.extract(moved))
        elapsed=perf_counter()-then
        pixels=[]
        if out.lens is not None:
            pred,inside=out.lens.project(points)
            pixels=np.where(inside,np.linalg.norm(pred-seen,axis=1),np.inf).tolist()
        before=[]
        after=[]
        if data is not None:
            _,(a,b),axis,obs=data
            changed=change_pixels(obs,H)
            before=list(score(a,initial,axis,changed))
            if out.lens is not None:
                after=list(score(a,out.lens,axis,changed))
        yield (sky,kind),(out.status,elapsed,len(seen),pixels,before,after)


def summary(records):
    def percentile(values,q):
        return round(float(np.percentile(values,q)),3) if len(values) else ''
    times=[r[1]*1000. for r in records]
    checked=[v for r in records for v in r[3]]
    row=dict(takes=len(records),accepted=sum(r[0]=='accepted' for r in records),
             median_ms=percentile(times,50),check_pairs=sum(r[2] for r in records),
             accepted_checks=len(checked),within2=sum(d<=2. for d in checked),
             check_median_px=percentile(checked,50),
             scheduled=sum(len(r[4]) for r in records),
             withheld=sum(len(r[4]) for r in records if r[0]!='accepted'))
    for col,name in [(4,'before'),(5,'after')]:
        valid=[v for r in records for v in r[col] if v is not None]
        row[name+'_scored']=len(valid)
        row[name+'_outside20']=sum(int(abs(v[0])>20.) for v in valid)
        row[name+'_along_m']=percentile([abs(v[0]) for v in valid],50)
        row[name+'_along_mps']=percentile([abs(v[3]) for v in valid],50)
        row[name+'_change_m']=percentile([abs(v[4]) for v in valid],50)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--skyline',action='store_true')
    args=parser.parse_args()
    if args.output.exists():
        parser.error('choose a new output')
    cv2.setNumThreads(1)
    method=skyline_transfer if args.skyline else reference_transfer
    groups=defaultdict(list)
    for shot,name in TEMPLATES.items():
        ref,cal=load(args.root/name,225)
        features=method.extract(ref)
        for base in sorted(args.root.glob(shot+'_*')):
            if base.name==name:
                continue
            statuses=[]
            for key,row in trial(base,cal,features,method):
                groups[key].append(row)
                statuses.append(row[0])
            print(shot,*statuses,flush=True)
    with args.output.open('x',newline='') as out:
        writer=csv.writer(out,lineterminator='\n')
        writer.writerow(['sky','motion',*summary([])])
        for key,rows in sorted(groups.items()):
            writer.writerow([*key,*summary(rows).values()])


if __name__=='__main__':
    main()
