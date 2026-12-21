"""Lens model in local ENU metres. Pixel centres at integer coordinates."""
from sitegeo import *
import cv2
from PIL import Image,ImageDraw
def axes(heading,pitch=0,roll=0):
    h,p,r=np.radians([heading,pitch,roll])
    forward=np.array([s(h)*c(p),c(h)*c(p),s(p)])
    right=np.array([c(h),-s(h),0])
    up=np.cross(right,forward)
    return np.array([forward,right*c(r)-up*s(r),up*c(r)+right*s(r)])
faces=np.stack([axes(h,p) for h,p in [(90,0),(180,0),(270,0),(0,0),(90,90),(90,-90)]])
def radial(t,k):
    v=t*t
    return t*(1+v*(k[0]+v*(k[1]+v*(k[2]+v*k[3]))))
def lens_from_record(meta,i,cropped=False):
    """Construct a sensor solely from the realized calibration, independent of mutable rig defaults."""
    n=meta['edge']
    k=meta['cameras'][f'cam{i}']
    h=k.get('height',n)
    offset=(n-h)/2 if cropped else 0
    prototype=dict(size=[n,h if cropped else n],principal_px=[k['cx'],k['cy']-offset],k=k['k'],fov=k['fov'])
    if k.get('focal_override_px',0)>0:prototype.update(focal_px=k['focal_override_px'])
    if 'projection' in k:
        prototype.update(projection=k['projection'],fit=k['fit'],active_height=h,focal_px=k['f_px'])
    lens=Lens(None,prototype)
    lens.eye=np.asarray(k['enu'])
    lens.R=np.array([k['forward'],k['right'],k['up']])
    return lens

class Lens:
    def law(self,t):
        if self.model==1:return np.tan(np.minimum(t,np.pi/2-1.e-8))
        if self.model==2:return 2*np.sin(t/2)
        if self.model==3:return 2*np.tan(t/2)
        return radial(t,self.k)
    def __init__(self,rig,cam):
        self.spec=cam
        self.w,self.h=cam['size']
        self.center=np.array(cam['principal_px'])
        self.radius=min(self.w,self.h)/2
        self.model=cam.get('projection',0)
        self.active=cam.get('active_height',self.h)
        if 'fit' in cam:self.radius=(self.active,self.w,np.hypot(self.w,self.active))[cam['fit']]/2
        self.theta=np.deg2rad(cam['fov']/2)
        self.k=cam['k']
        self.f=cam.get('focal_px',self.radius/self.law(self.theta))
        if self.model==1 and cam.get('fit')==1:
            self.radius=np.hypot(self.w,self.active)/2
            self.theta=np.arctan(self.radius/self.f)
        self.tgrid=np.linspace(0,self.theta,8193)
        self.rgrid=self.f*self.law(self.tgrid)
        if np.any(np.diff(self.rgrid)<=0):raise ValueError('non-monotonic lens')
        if rig is None:return
        frame=axes(rig['heading_deg'],rig.get('pitch_deg',0),rig.get('roll_deg',0))
        self.R=axes(90+cam['yaw'],cam['pitch'],cam['roll'])@np.diag([1,-1,1])@frame
        self.eye=enu(*rig['mount_lon_lat'],rig['roof_msl_m']+rig['mast_m']+geoid)+np.array(cam['offset_fru_m'])@frame
    def project(self,xyz):
        a=(np.asarray(xyz)-self.eye)@self.R.T
        side=a[...,1:]*[1,-1]
        d=np.linalg.norm(side,axis=-1)
        t=np.arctan2(d,a[...,0])
        r=self.f*self.law(t)
        uv=self.center+side*(r/np.maximum(d,1e-12))[...,None]
        valid=(t<=self.theta)&(r<=self.radius)&(np.linalg.norm(a,axis=-1)>0)&np.all((uv>=-.5)&(uv<[self.w-.5,self.h-.5]),axis=-1)
        return uv,valid&(abs(uv[...,1]-(self.h-1)/2)<=self.active/2)
    def rays(self,uv):
        xy=np.asarray(uv)-self.center
        r=np.linalg.norm(xy,axis=-1)
        t=np.interp(r,self.rgrid,self.tgrid)
        a=s(t)/np.maximum(r,1e-12)
        inside=(r<=min(self.radius,self.rgrid[-1]))&(abs(np.asarray(uv)[...,1]-(self.h-1)/2)<=self.active/2)
        return np.stack([c(t),a*xy[...,0],-a*xy[...,1]],axis=-1)@self.R,inside
    def fisheye(self,imgs,face_fov):
        if np.linalg.norm(self.spec['offset_fru_m'])>1e-8:
            raise ValueError('Distinct optical centres require a separate cubemap per viewpoint')
        n=imgs[0].shape[0]
        f=n/2/np.tan(np.radians(face_fov/2))
        out=np.zeros((self.h,self.w,3),np.uint8)
        for start in range(0,self.h,128):
            end=min(self.h,start+128)
            yy,xx=np.mgrid[start:end,:self.w]
            rays,ok=self.rays(np.stack([xx,yy],axis=-1))
            face=np.argmax(rays@faces[:,0].T,axis=-1)
            for i,img in enumerate(imgs):
                use=ok&(face==i)
                if not np.any(use):continue
                p=rays[use]@faces[i].T
                xy=(p[:,1:]*[f,-f]/p[:,:1]+(n-1)/2).astype(np.float32)
                if xy.min()<0 or xy.max()>n-1: raise ValueError('cubemap underscan')
                out[start:end][use]=np.concatenate([cv2.remap(img,chunk[:,None,:],None,cv2.INTER_LINEAR)[:,0] for chunk in np.array_split(xy,len(xy)//30000+1)])
        return out
def contact(paths,dest,cols=3,edge=430):
    canvas=Image.new('RGB',(cols*edge,((len(paths)+cols-1)//cols)*(edge+28)),(22,26,30))
    draw=ImageDraw.Draw(canvas)
    for i,path in enumerate(paths):
        x,y=(i%cols)*edge,(i//cols)*(edge+28)
        im=Image.open(path).convert('RGB')
        im.thumbnail((edge,edge),Image.Resampling.LANCZOS)
        canvas.paste(im,(x,y))
        draw.text((x+8,y+edge+5),path.stem,fill='white')
    canvas.save(dest)
if __name__=='__main__':
    rig=read_json('Data/rig.json')
    cap=ROOT/'Results/Capture'
    imgs=[np.asarray(Image.open(cap/f'face{i}.png').convert('RGB')) for i in range(6)]
    paths=[]
    for cam in rig['cameras']:
        lens=Lens(rig,cam)
        out=lens.fisheye(imgs,rig['face_fov'])
        path=cap/(cam['id']+'.png')
        Image.fromarray(out).save(path,compress_level=2)
        paths.append(path)
    contact(paths,ROOT/'Results/Fisheyes.png')
