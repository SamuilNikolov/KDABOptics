"""Top strand contrast relative to adjacent grass. Fixed survey spans, eye zero."""
import numpy as np
from PIL import Image
import cv2
from hybrid_site import base
from audit_tiles import inspect
from night_report import ROOT,read,export
from optics import lens_from_record
cv2.setNumThreads(1)
def study():
    p,_,uv,_,_=inspect(base/'Hybrid/branches.glb')
    # Keep sections clear of both supports and the cross-arm hardware.
    line=p[uv[:,0]==.625].reshape(-1,2,3,3).mean(2)[756:850]
    sample=np.arange(-52.,-11.,.02)
    f=(sample+56)/2
    q=line[f.astype(int)]
    xyz=q[:,0]+(q[:,1]-q[:,0])*(f%1)[:,None]
    rows=[]
    for prefix in ('R_fps*','K_line*'):
        for d in sorted(ROOT.glob(prefix)):
            if read(d/'state.json',{}).get('stage')!='complete':continue
            a=d/'00_B739_ring'
            info=read(a/'trial.json')
            edge=info['edge']
            l=lens_from_record(dict(edge=edge,cameras=info['lenses']),0,True)
            xy,ok=l.project(xyz)
            assert np.all(np.diff(xy[:,0])>0)
            x=np.arange(np.ceil(xy[0,0]),np.floor(xy[-1,0]))
            y=np.interp(x,xy[:,0],xy[:,1])
            station=np.interp(x,xy[:,0],sample)
            valid=(np.interp(x,xy[:,0],ok.astype(float))>.99)&(abs(station+34)>2)
            valid&=np.hypot(x-l.center[0],y-l.center[1])<l.radius-8
            with Image.open(a/'Camera0.png') as im:
                gray=np.array(im.convert('L'),dtype='f')[:edge]
            def trace(z):
                return cv2.remap(gray,x.astype('f'),(y+z).astype('f'),cv2.INTER_LINEAR).ravel()
            contrast=trace(-3)-trace(0)
            values=contrast[valid]
            delta=np.diff(contrast)[valid[:-1]&valid[1:]]
            rows.append(dict(run=d.name,edge=edge,columns=len(values),mean=round(float(values.mean()),3),
                             p95=round(float(np.percentile(values,95)),3),
                             rms_step=round(float(np.sqrt(np.mean(delta**2))),3),
                             dark_pct=round(float(np.mean(values>16)*100),2)))
    export('cables.csv',rows)
    return rows
if __name__=='__main__':
    for row in study():print(row)
