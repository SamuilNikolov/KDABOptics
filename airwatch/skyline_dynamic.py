"""Vary the pointing and focal scale of one fixed-center camera during a replay."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from .camera_geometry_replay import prepare,px,causal
from .pixel_tracks import pixels
from .reference_trials import projection
from .skyline_transfer import extract,transfer
from . import background_flow
from .register_frame import FixedCenter

POLICIES=('nominal','untracked','every','hold10','hold5','hold2')
FLOW=('nominal','untracked','hold10','predict10','buffer10')


def warp(lens,t,forward=None):
    """Known motion for image formation only, independent of observed aircraft."""
    radians=np.deg2rad([.28*np.sin(1.41*t),-.065*np.sin(.93*t),.205*np.sin(1.15*t)])
    f=lens.f*(1.+.105*np.sin(1.79*t))
    x,y=lens.center
    project=np.array([[x,f,0.],[y,0.,-f],[1.,0.,0.]])
    inv=np.linalg.inv(projection(lens)) if forward is None else forward
    return project@Rotation.from_rotvec(radians).as_matrix()@lens.R@inv


def state(history,s,period):
    """Hold only in the current update interval, including explicit rejections."""
    return history.get(s-s%period)


def blend_ray(history,s,p,*,buffered):
    """Optical ray from an angular-rate prediction or a delayed interpolation."""
    left=s-s%3
    anchor=history.get(left)
    if anchor is None:
        return None
    if left==s:
        return anchor.rays(p[None])[0][0]
    sign=1 if buffered else -1
    other=history.get(left+sign*3)
    if other is None:
        return None
    t=(s-left)/(sign*3)
    turn=Rotation.from_matrix(other.R@anchor.R.T).as_rotvec()
    basis=Rotation.from_rotvec(turn*t).as_matrix()@anchor.R
    f=anchor.f+(other.f-anchor.f)*t
    if f<=0.:
        return None
    x,y=p-anchor.center
    v=np.array([f,x,-y])@basis
    return v/np.linalg.norm(v)


def comparison(data,H,history,policy):
    """Back-project the transformed optical anchor using the delivered camera model."""
    if data is None:
        return []
    _,(a,b),axis,(t,uv,epochs)=data
    rays,inside=a.rays(uv[0])
    r=np.zeros_like(rays)
    ok=np.zeros(len(r),bool)
    for j,s in enumerate(np.rint(30.*t).astype(int)):
        if s not in H:
            continue
        if policy=='nominal':
            lens,p=b,uv[1,j]
        else:
            x=H[s]@np.r_[uv[1,j],1.]
            p=x[:2]/x[2]
            if (p<0.).any() or (p>=[b.w,b.h]).any():
                continue
            if policy=='untracked':
                lens=b
            elif policy in ('predict10','buffer10'):
                ray=blend_ray(history,s,p,buffered=policy=='buffer10')
                if ray is not None:
                    r[j],ok[j]=ray,True
                continue
            else:
                lens=state(history,s,dict(every=1,hold10=3,hold5=6,hold2=15)[policy])
                if lens is None:
                    continue
        v,valid=lens.rays(p[None])
        r[j]=v[0]
        ok[j]=valid[0]
    # Invalid slots are excluded even when a previous calibration was accepted.
    r[~ok]=rays[~ok]
    sol=px.pair.intersect(a.eye,rays,b.eye,r)
    errors=[]
    for now,mask,original,center,velocity in epochs:
        use=mask&inside&ok&sol.valid
        fit=causal(t[use],sol.midpoint[use],float(now))
        if policy=='nominal':
            np.testing.assert_allclose(fit,original,atol=1.e-5)
        if fit is None:
            errors.append(None)
        else:
            delta=fit[0]-center
            errors.append((delta@axis,delta[2],(fit[1]-velocity)@axis,
                           (fit[0]-original[0])@axis))
    return errors


def run(base,flow=False,auto=False):
    data=prepare(base)
    lens=px.read(base/'1')[0]
    inverse=np.linalg.inv(projection(lens))
    meta=json.loads((base/'1'/'capture.json').read_text())
    history={}
    H={}
    elapsed=[]
    ref=None
    mirror_count=mirror_pass=0
    for s,image in pixels(base/'1',meta['frames']):
        if s==0:
            gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            if auto:
                ref=FixedCenter(lens,gray)
            else:
                ref=background_flow.template(lens,gray) if flow else extract(gray)
            continue
        if s<30 or s>420:
            continue
        if ref is None:
            raise ValueError('missing reference at slot zero')
        H[s]=warp(lens,s/30.,inverse)
        if (flow or auto) and s%3:
            continue
        frame=cv2.warpPerspective(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY),H[s],(lens.w,lens.h))
        start=perf_counter()
        if auto:
            result=ref.update(frame)
        elif flow:
            result=background_flow.transfer(lens,ref,frame)
        else:
            result,_=transfer(lens,ref,extract(frame))
        elapsed.append(1000.*(perf_counter()-start))
        history[s]=result.lens
        if s%30==0:
            mirror_count+=1
            if auto:
                wrong=ref.update(cv2.flip(frame,1))
            elif flow:
                wrong=background_flow.transfer(lens,ref,cv2.flip(frame,1))
            else:
                wrong,_=transfer(lens,ref,extract(cv2.flip(frame,1)))
            mirror_pass+=int(wrong.lens is not None)
    counts=dict(frames=len(history),registered=sum(v is not None for v in history.values()),
                mirrored=mirror_count,mirror_pass=mirror_pass)
    policies=FLOW if flow or auto else POLICIES
    return counts,elapsed,{p:comparison(data,H,history,p) for p in policies}


def summary(records,policy):
    times=[v for _,ts,_ in records for v in ts]
    err=[v for _,_,stats in records for v in stats[policy]]
    solved=[row for row in err if row is not None]
    row=dict(takes=len(records))
    for key in ('frames','registered','mirrored','mirror_pass'):
        row[key]=sum(c[key] for c,_,_ in records)
    row.update(median_ms=round(float(np.median(times)),3),
               p95_ms=round(float(np.percentile(times,95)),3),
               baseline=len(err),scored=len(solved),
               outside20=sum(int(abs(v[0])>20.) for v in solved))
    for j,field in enumerate(('along_m','up_m','along_mps','change_m')):
        for q in (50,90):
            row[f'{field}_abs_p{q}']=(round(float(np.percentile(
                np.abs([v[j] for v in solved]),q)),3) if solved else '')
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    method=p.add_mutually_exclusive_group()
    method.add_argument('--flow',action='store_true')
    method.add_argument('--auto',action='store_true')
    a=p.parse_args()
    if a.output.exists():
        p.error('choose a new output')
    cv2.setNumThreads(1)
    groups=defaultdict(list)
    for base in sorted(a.root.glob('*_1')):
        if any((q/'STOP').exists() for q in [a.root,a.root.parent,a.root.parent.parent,*a.stop_dir]):
            raise SystemExit('Stopped')
        shot,sky,_=base.name.split('_')
        result=run(base,a.flow,a.auto)
        for key in ('all',sky):
            groups[key].append(result)
        print(shot,sky,result[0],flush=True)
    if not groups:
        raise ValueError('missing replay pairs')
    with a.output.open('x',newline='') as out:
        writer=csv.writer(out,lineterminator='\n')
        writer.writerow(['condition','policy',*summary(groups['all'],'nominal')])
        for key,records in sorted(groups.items()):
            for policy in FLOW if a.flow or a.auto else POLICIES:
                writer.writerow([key,policy,*summary(records,policy).values()])


if __name__=='__main__':
    main()
