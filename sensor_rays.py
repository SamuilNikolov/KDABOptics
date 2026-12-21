"""Independent optical consistency test at fixed world directions below the horizon.
Compare matched rays without fitting image features, changing poses or re-aligning
data. Does not test geographic ground truth. Credits and recordings are untouched.
"""
from night_report import ROOT,OUT,read,export
from optics import np,lens_from_record
from functools import lru_cache
import cv2
cv2.setNumThreads(1)

def camera(t,i):
    return lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True)

def image(folder,i,lens):
    path=folder/f'Camera{i}.png'
    a=cv2.imdecode(np.fromfile(path,'u1'),cv2.IMREAD_GRAYSCALE)
    assert a.shape[1]==lens.w and len(a)>lens.h
    # Remove large-scale falloff and low-frequency illumination differences.
    y=a[:lens.h].astype(np.float32)
    return cv2.GaussianBlur(y,(7,7),.75)-cv2.GaussianBlur(y,(19,19),3.)

@lru_cache(maxsize=6)
def positions(ref,i):
    t=read(ref/'trial.json')
    a=camera(t,i)
    y,x=np.mgrid[16:a.h-16:3,16:a.w-16:3]
    points=np.stack((x,y),-1)
    r,ok=a.rays(points)
    keep=ok&(r[...,2]<-.045)&(np.linalg.norm(points-a.center,axis=2)<a.radius-16)
    rays=r[keep]
    samples=image(ref,i,a)[y[keep],x[keep]]
    return a,rays,samples

def corr(a,b):
    x=a-a.mean()
    y=b-b.mean()
    return float((x*y).mean()/np.sqrt((x*x).mean()*(y*y).mean()))

def test_eye(ref,other,i):
    a,rays,src=positions(ref,i)
    t=read(other/'trial.json')
    b=camera(t,i)
    assert np.linalg.norm(a.eye-b.eye)<1e-5 and np.allclose(a.R,b.R,rtol=0,atol=1e-6)
    uv,valid=b.project(rays+b.eye)
    keep=valid&(np.linalg.norm(uv-b.center,axis=1)<b.radius-16)&(uv>16).all(1)&(uv<[b.w-17,b.h-17]).all(1)
    assert keep.sum()>800
    uv=uv[keep]
    expected=src[keep]
    inv,ok=b.rays(uv)
    assert ok.all()
    delta=np.linalg.norm(inv-rays[keep],axis=1)
    assert delta.max()<5e-7
    field=image(other,i,b)
    def compare(shift):
        pix=(uv+shift).astype('f')
        vals=np.concatenate([cv2.remap(field,part.reshape(-1,1,2),None,cv2.INTER_LINEAR).ravel()
                            for part in np.array_split(pix,1+len(pix)//20000)])
        return corr(expected,vals)
    match=compare((0,0))
    offsets=[compare(k) for k in [(1,0),(-1,0),(0,1),(0,-1)]]
    return dict(run=other.parent.name,eye=i,points=int(keep.sum()),
        inverse_max_microrad=round(float(delta.max())*1e6,5),
        aligned=round(match,5),right1=round(offsets[0],5),left1=round(offsets[1],5),
        down1=round(offsets[2],5),up1=round(offsets[3],5),
        gap=round(match-max(offsets),5),best=match>max(offsets))

def run():
    rows=[]
    ref=ROOT/'N3_eye1024_0/00_B739_ring'
    for p in sorted(ROOT.glob('N3_eye*')):
        if read(p/'state.json',{}).get('stage')!='complete' or p==ref.parent:continue
        subset=[test_eye(ref,p/'00_B739_ring',i) for i in range(6)]
        rows.extend(subset)
        print(p.name,sum(x['best'] for x in subset),'of 6',min(x['aligned'] for x in subset),min(x['gap'] for x in subset))
    if rows:export('sensor_rays.csv',rows)
    return rows

if __name__=='__main__':run()
