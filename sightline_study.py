"""Locate the nearest tall returns along measured camera rays using local USGS points only."""
from night_report import ROOT,read,export
from optics import lens_from_record
import numpy as np
def survey():
    data=np.load('Data/Lidar/district.npy',mmap_mode='r')
    p=data[::2]
    trees=p[(p[:,3]==1)&(p[:,2]>8)&(p[:,0]<-400),:3]
    rows=[]
    for source in sorted((ROOT/'L_leaf2_2050').glob('*/trial.json')):
        t=read(source)
        camera=lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),0,True)
        u=camera.R[0,:2]
        u=u/np.linalg.norm(u)
        right=np.array([u[1],-u[0]])
        q=trees[:,:2]-camera.eye[:2]
        depth=q[:,0]*u[0]+q[:,1]*u[1]
        slope=(q[:,0]*right[0]+q[:,1]*right[1])/depth
        spans=np.arange(-3,3.01,1.5)
        for start in range(1900,4300,200):
            for angle in spans:
                valid=(depth>=start)&(depth<start+200)&(np.abs(slope-np.tan(np.deg2rad(angle)))<.0131)
                block=trees[valid]
                if len(block)<25:continue
                top=round(float(np.percentile(block[:,2],98)),2)
                xy=camera.eye[:2]+(u+right*np.tan(np.deg2rad(angle)))*(start+100)
                rows.append(dict(view=source.parent.name,zone=start+100,angle=angle,east=round(xy[0]),north=round(xy[1]),
                                 samples=len(block),z98=top,high=int((block[:,2]>16).sum())))
    export('sightlines.csv',rows)
    return rows
if __name__=='__main__':
    for r in survey():
        if r['zone']>=3200 and r['high']>4:print(r['view'],r['zone'],r['angle'],r['east'],r['north'],r['z98'],r['high'])
