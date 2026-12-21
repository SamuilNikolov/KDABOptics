"""Check transport direction from the credited 145-degree ring films.
Use unoccluded regions well above the horizon. High-pass luma reduces
sensitivity to fixed lens falloff. Separate static ground check."""
import csv,json
from pathlib import Path
import numpy as np
import cv2
cv2.setNumThreads(1)
R=Path(__file__).parent/'Results/Overnight'
def readfilm(p):
    cap=cv2.VideoCapture(str(p/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    assert cap.isOpened()
    out=[]
    n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    for k in [0,n-2]:
        cap.set(cv2.CAP_PROP_POS_FRAMES,k)
        ok,im=cap.read()
        assert ok
        out.append(cv2.cvtColor(im,cv2.COLOR_BGR2GRAY).astype(np.float32))
    cap.release()
    return out
def rows(tag):
    p=R/tag/'00_B739_ring'
    if not (p/'trial.json').exists():return
    trial=json.loads((p/'trial.json').read_text())
    first,last=readfilm(p)
    if (p/'cloud_shift.csv').exists():
        delta=np.loadtxt(p/'cloud_shift.csv',delimiter=',',skiprows=1)[:,1:]
        wind=np.r_[delta[-1]-delta[0],0.]
    else:wind=np.array([3.,1.,0.])*17./1825.
    y,x=np.mgrid[0:624:3,0:624:3].astype(float)-311.5
    r=np.maximum(.001,np.hypot(y,x))
    az,el=np.radians([trial['weather'][s] for s in ['sun_azimuth','sun_elevation']])
    sun=np.array([np.sin(az)*np.cos(el),np.cos(az)*np.cos(el),np.sin(el)])
    for i in range(6):
        cam=trial['lenses']['cam'+str(i)]
        assert cam['fov']==145 and cam['projection']==0 and not any(cam['k'])
        basis=np.asarray([cam[k] for k in ['right','up','forward']])
        f=cam['f_px']*624/trial['edge']
        v=np.stack([np.sin(r/f)*x/r,-np.sin(r/f)*y/r,np.cos(r/f)],axis=2)@basis
        sky=(r<268)&(v[:,:,2]>.26)&((v@sun)<.94)
        ground=(r<293)&(v[:,:,2]<-.09)
        top=96+i//3*680;left=16+i%3*640
        def cut(im):return im[top:top+624,left:left+624]
        def band(im):return im-cv2.GaussianBlur(im,(0,0),7.)
        a,b=cut(first),cut(last)
        s,t=band(a),band(b)[::3,::3]
        def error(k):
            q=(v-k*wind*v[:,:,2:])@basis.T
            h=np.hypot(q[:,:,0],q[:,:,1])
            z=f*np.arctan2(h,q[:,:,2])/np.maximum(h,1.e-8)
            uv=(311.5+z[:,:,None]*q[:,:,:2]*[1,-1]).astype('float32')
            value=cv2.remap(s,uv,None,cv2.INTER_LINEAR)
            return round(float(np.mean(np.abs(value[sky]-t[sky]))),4)
        yield dict(tag=tag,camera=i,east=round(float(wind[0]),6),north=round(float(wind[1]),6),
                   ground_mae=round(float(np.mean(np.abs((a-b)[::3,::3][ground]))),4),
                   static_mae=error(0.),wind_mae=error(1.),opposite_mae=error(-1.))
if __name__=='__main__':
    result=[r for name in ['P_ring0','X_sky0','X_sky1','X_sky2'] for r in rows(name)]
    with (R/'Review'/'wind.csv').open('w',newline='') as fp:
        c=csv.DictWriter(fp,fieldnames=result[0])
        c.writeheader()
        c.writerows(result)
    for tag in sorted(set(r['tag'] for r in result)):
        batch=[r for r in result if r['tag']==tag]
        print(tag,{k:round(float(np.mean([r[k] for r in batch])),3) for k in result[0] if k.endswith('_mae')})
