"""Estimate rooftop ground footprints from local mesh and reported camera rays.
Ignore buildings and canopy for this geometric scale check. No image samples."""
from ground import Ground
from night_report import ROOT,read,export
from optics import lens_from_record
import numpy as np

def intersect(lens,ground,uv):
    rays,valid=lens.rays(uv)
    assert np.all(valid) and np.all(rays[...,2]<0)
    height=np.zeros_like(rays[...,2])
    for _ in range(9):
        r=(height-lens.eye[2])/rays[...,2]
        en=lens.eye[:2]+rays[...,:2]*r[...,None]
        height=ground.z(en)
    return np.concatenate([en,height[...,None]],axis=-1),r

def probe():
    ground=Ground()
    rows=[]
    for take in ['00_B739_rotate','01_A320neo_land']:
        d=read(ROOT/'K2_posts1_2050'/take/'trial.json')
        lens=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),1,True)
        grid=np.array([(x,y) for y in [445,490,540,575,615,675,710] for x in (185,593,840,1110,1250)])
        points,r=intersect(lens,ground,grid)
        dx,_=intersect(lens,ground,grid+[1,0])
        dy,_=intersect(lens,ground,grid+[0,1])
        for (x,y),(e,n,z),dist,u,v in zip(grid,points,r,np.linalg.norm(points-dx,axis=1),np.linalg.norm(points-dy,axis=1)):
            rows.append(dict(take=take,x=x,y=y,east=round(e,2),north=round(n,2),z=round(z,2),range_m=round(dist,1),
                             horizontal_cm=round(u*100,1),vertical_cm=round(v*100,1)))
            if x==840:print(*rows[-1].values())
    export('ground_footprint.csv',rows)
if __name__=='__main__':probe()
