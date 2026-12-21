"""Measure local lidar coverage of westward sightlines.
Directions and support entirely from the known lens and independent USGS returns.
A lack of local coverage says nothing about trees outside the survey.
"""
from night_report import ROOT,read,export
from optics import lens_from_record
import numpy as np
from scipy.spatial import cKDTree

def west():
    pts=np.load('Data/Lidar/district.npy',mmap_mode='r')
    xyz=pts[(pts[:,0]<-1350)&(pts[:,1]>-1750)&(pts[:,1]<300)]
    structures=xyz[xyz[:,3]==6,:3]
    a=xyz[(xyz[:,3]==1)&(xyz[:,2]>8.)&(xyz[:,2]<33.),:3]
    support=cKDTree(a).query_ball_point(a,5.5,return_length=True)
    site=cKDTree(structures[:,:2]).query(a[:,:2])[0]
    return a[(support>=6)&(site>9.)]

def study():
    data=west()
    rows=[]
    for label in ('00_B739_rotate','01_A320neo_land'):
        trial=read(ROOT/'V2_west0'/label/'trial.json')
        c=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),0,True)
        uv,ok=c.project(data)
        distances=np.linalg.norm(data-c.eye,axis=1)
        for col in range(0,c.w,80):
            r,valid=c.rays(np.array([[col+39.5,c.h*.5]]))
            assert valid[0]
            bearing=np.degrees(np.arctan2(r[0,0],r[0,1]))%360
            sites=[]
            for e in (-2100,-2400,-2700,-3000,-3300):
                sites.append(round(c.eye[1]+(e-c.eye[0])*r[0,1]/r[0,0]))
            keep=ok&(uv[:,0]>=col)&(uv[:,0]<col+80)
            y=uv[keep,1]
            top=np.percentile(y,1) if len(y) else np.nan
            heights=data[keep,2]
            near=distances[keep][y<=top+2]
            rows.append(dict(actor=trial['actor'],col=col,bearing=round(bearing,3),
                count=int(keep.sum()),p99_elevation_m=round(float(np.percentile(heights,99)),2) if len(y) else '',
                highest_supported_row=round(float(top),2) if len(y) else '',
                top_distance_m=round(float(np.median(near)),1) if len(near) else '',
                **{f'north_at_west_{e}m':n for e,n in zip([2100,2400,2700,3000,3300],sites)}))
    export('canopy_sightline.csv',rows)
    return rows

if __name__=='__main__':
    for r in study()[::3]:print(*r.values())
