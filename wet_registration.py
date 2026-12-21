"""Independent registration check against projected runway meshes, wet/dry render pairs."""
import cv2
import numpy as np
from ground import Ground
from runway_view import runway_frame
from field_surface import start,forward,right,length
from optics import lens_from_record
from night_report import ROOT,read,export

def footprints(g):
    for k,(p,a,b,L),half in [('07L',runway_frame('07L'),22.86),('07R',runway_frame('07R'),15.24),
                            ('16',(start,forward,right,length),22.86)]:
        d=np.linspace(0,L,int(L/2)+1)
        xy=p+d[:,None,None]*a+np.linspace(-half,half,9)[None,:,None]*b
        yield k,np.dstack([xy,g.z(xy)])

def mask(cam,xyz):
    im=np.zeros((cam.h,cam.w),np.uint8)
    uv,_=cam.project(xyz)
    uv=np.int32(np.rint(np.clip(uv,-2e5,2e5)*16))
    polys=np.stack([uv[:-1,:-1],uv[1:,:-1],uv[1:,1:],uv[:-1,1:]],axis=2).reshape(-1,4,2)
    valid=((polys.max(axis=1)>=-16)&(polys.min(axis=1)<np.array([cam.w,cam.h])*16)).all(axis=1)
    for q in polys[valid]:cv2.fillConvexPoly(im,q,1,shift=4)
    return im

def load(path,i,h):
    pix=cv2.imdecode(np.fromfile(path/f'Camera{i}.png',np.uint8),1)
    return cv2.cvtColor(pix[:h],cv2.COLOR_BGR2GRAY).astype(float)

def run(dry='W_dry',wet='W_damp'):
    strips=dict(footprints(Ground()))
    rows=[]
    for trial in sorted((ROOT/dry).glob('*/trial.json')):
        a=trial.parent
        b=ROOT/wet/a.name
        d=read(trial)
        w=read(b/'trial.json')
        if not w:continue
        for i in (0,1):
            c=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),i,True)
            other=lens_from_record(dict(edge=w['edge'],cameras=w['lenses']),i,True)
            assert np.allclose(c.eye,other.eye) and np.allclose(c.R,other.R) and np.isclose(c.f,other.f)
            diff=load(b,i,c.h)-load(a,i,c.h)
            masks={k:mask(c,mesh) for k,mesh in strips.items()}
            outside=cv2.dilate(np.maximum.reduce(list(masks.values())),np.ones((5,5),np.uint8))==0
            for k,m in list(masks.items())+[('off +2px',outside)]:
                y,x=np.nonzero(m)
                if not len(y):continue
                v=diff[y,x]
                changed=np.abs(v)>12
                rows.append(dict(shot=a.name,camera=i,strip=k,ymin=int(y.min()),ymax=int(y.max()),
                     pixels=len(v),changed=int(changed.sum()),mean_change=round(float(v.mean()),2),
                     p95_abs=round(float(np.percentile(abs(v),95)),2)))
                print(a.name,i,k,y.min(),y.max(),len(v),changed.sum(),round(v.mean(),1))
    export('wet_registration.csv',rows)

if __name__=='__main__':run()
