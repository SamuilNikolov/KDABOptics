"""Set a static paired view for the entire outbound pass using geometric coverage.
No camera tracking, image analysis or replay edits. Raw aircraft geometry is in
local metres in a frame whose X points aft, Y starboard, Z up.
"""
from pathlib import Path
import json,math
import numpy as np
from scipy.spatial import ConvexHull
from flight import Fleet
from optics import axes,lens_from_record
from night_report import ROOT,read,export
from mesh_audit import parts

def envelope(actor):
    v=parts(actor)[0]/100
    hull=ConvexHull(v)
    x=v[hull.vertices]*np.array([-1,1,1])
    assert 7<np.ptp(x[:,0])<46 and 10<np.ptp(x[:,1])<37 and np.max(x[:,2])<15
    return x

def directions(fleet,actor,time,lens,vertices):
    state=fleet.at(time)[actor]
    mats=np.stack([axes(*s[3:]) for s in state])
    corners=vertices@mats+state[:,None,:3]
    return corners-lens.eye

def project(rays,lens):
    assert rays[...,0].min()>0
    uv=rays[...,1:]/rays[...,:1]
    bound=(abs(uv)*[1.,lens.w/lens.h]).max(axis=(1,2))
    fov=2*np.degrees(np.arctan(bound))
    return fov,np.ptp(uv[...,0],axis=1)*lens.w*.5

def centre_angles(vectors,lens):
    # Centre the full arc once before recording. Iteratively recenter the
    # rectangular angular envelope, maintaining a level horizon.
    front=lens.R[0]
    h=np.degrees(np.arctan2(front[0],front[1]))
    p=np.degrees(np.arctan2(front[2],np.linalg.norm(front[:2])))
    original=np.array([h,p])
    for _ in range(4):
        rays=vectors@axes(h,p,0).T
        angles=np.degrees(np.arctan2(rays[...,1:],rays[...,:1]))
        dh,dp=.5*(angles.min(axis=(0,1))+angles.max(axis=(0,1)))
        h+=dh/np.cos(np.radians(p))
        p+=dp
    return np.round(np.array([h,p])-original,3),axes(h,p,0)

def plan():
    rows=[]
    fleet=Fleet()
    for folder in sorted((ROOT/'T2_light1_2350').glob('*_outbound')):
        trial=read(folder/'trial.json')
        key=trial['actor']
        vertices=envelope(key)
        centre=fleet.event(key,'liftoff')+(14.2 if key in ('A320neo','B739') else 14.)
        for eye in (0,1):
            lens=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),eye,True)
            dt=np.arange(-4.25,4.2501,.025)
            vectors=directions(fleet,key,dt+centre,lens,vertices)
            fov,w=project(vectors@lens.R.T,lens)
            for duration in (4,6,8):
                zone=np.abs(dt)<=duration*.5+.15
                needed=math.ceil(2*np.degrees(np.arctan(np.tan(np.radians(fov[zone].max()*.5))/.90)))
                before=trial['lenses'][f'cam{eye}']['fov']
                offset,rotation=centre_angles(vectors[zone],lens)
                new,span=project(vectors@rotation.T,lens)
                optimal=math.ceil(2*np.degrees(np.arctan(np.tan(np.radians(new[zone].max()*.5))/.90)))
                rows.append(dict(actor=key,eye=eye,duration=duration,current=before,proposed=needed,
                    original_full_pct=round(float((fov[zone]<=before).mean()*100),2),
                    predicted_center_width_px=round(float(w[len(w)//2]/np.tan(np.radians(needed*.5))),1),
                    yaw_delta=offset[0],pitch_delta=offset[1],adjusted_fov=optimal,
                    adjusted_center_width_px=round(float(span[len(span)//2]/np.tan(np.radians(optimal*.5))),1)))
    export('passage_fit.csv',rows)
    return rows
if __name__=='__main__':
    for r in plan():
        if r['eye']==0:print(*r.values())
