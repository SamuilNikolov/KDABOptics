"""Independent district height envelope projected into the recorded runway cameras.
Estimates apply only through western boundary of the local USGS sample. The
non-building class is unclassified returns, including both pavement and trees."""
from pathlib import Path
import csv,json
import numpy as np
from optics import lens_from_record
R=Path(__file__).resolve().parent/'Results/Overnight'
def profile(tag='C_clear1500'):
    d=np.load('Data/Lidar/district.npy',mmap_mode='r')
    q=d[(d[:,0]<-1410)&(d[:,1]>-1500)&(d[:,1]<100)]
    for name in ['00_B739_rotate','02_A320neo_land']:
        t=json.loads((R/tag/name/'trial.json').read_text())
        c=lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),0,True)
        pts=q[:,:3].astype('float64')
        uv,keep=c.project(pts)
        along=np.linalg.norm(pts[:,:2]-c.eye[:2],axis=1)
        keep&=(along>3200)&(pts[:,2]>6)&(pts[:,2]<80)
        horizon=c.project(c.eye+np.r_[c.R[0,:2]*3800,0])[0][1]
        left=uv[keep,0]
        top=uv[keep,1]
        coords=pts[keep]
        dist=along[keep]
        cls=q[keep,3]
        for i in range(0,1280,32):
            sel=np.flatnonzero((left>=i)&(left<i+32))
            if not len(sel):continue
            highest=sel[np.argmin(top[sel])]
            east,north,z=coords[highest]
            yield dict(case=name,col=i+16,n=int(len(sel)),horizon=round(float(horizon),2),
                top_px=round(float(top[highest]),2),robust_px=round(float(np.percentile(top[sel],1)),2),
                z_m=round(z,2),distance_m=round(dist[highest],2),east=round(east,1),north=round(north,1),
                category=int(cls[highest]),buildings=int((cls[sel]==6).sum()))
if __name__=='__main__':
    rows=list(profile())
    with (R/'Review'/'district_height.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    for name in sorted(set(r['case'] for r in rows)):
        group=[r for r in rows if r['case']==name]
        print(name,'horizon',group[0]['horizon'],'bins',len(group),'top',np.round(np.percentile([r['top_px'] for r in group],[5,50,95]),1),
               'robust',np.round(np.percentile([r['robust_px'] for r in group],[5,50,95]),1),'building bins',sum(r['buildings']>0 for r in group))
