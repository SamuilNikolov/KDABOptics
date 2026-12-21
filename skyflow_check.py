"""Test wind transport on the uncompressed companion view and the delivered film.
A planar layer carried by wind has a known displacement in ray space. Compare
initial and final sky detail after compensating with the recorded displacement,
no compensation, and the opposite displacement. Sample only high elevation sky.
No detected objects, motion estimation or camera tracking.
"""
from night_report import ROOT,read,export
from optics import np,lens_from_record
import cv2,sys
cv2.setNumThreads(1)

def film_endpoints(folder):
    clip=read(folder/'film.json')
    assert clip['size'][0]==1936 and clip['camera_indices']==[0,1]
    v=cv2.VideoCapture(str(folder/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    assert v.isOpened()
    pages=[]
    try:
        for i in (0,clip['frames']-1):
            if i:v.set(cv2.CAP_PROP_POS_FRAMES,i)
            ok,img=v.read()
            assert ok
            pages.append(cv2.cvtColor(img[96:627,976:1920],cv2.COLOR_BGR2GRAY))
    finally:v.release()
    return pages,np.array([clip['serials'][0],clip['serials'][-1]])

def endpoints(folder,h):
    return [cv2.imdecode(np.fromfile(folder/(s+'Context.png'),np.uint8),0)[:h] for s in ('Start','End')]

def sky_rays(lens,width,sun):
    scale=width/lens.w
    y,x=np.mgrid[10:int(.35*lens.h*scale):2,int(.21*width):int(.79*width):2]
    pixel=np.column_stack((x.ravel(),y.ravel()))
    grid=(pixel+.5)/scale-.5
    rays,in_frame=lens.rays(grid)
    keep=in_frame&(rays[:,2]>.225)&(rays@sun<.94)
    return pixel[keep],rays[keep]

def coordinates(lens,ray,wind,scale):
    # Intersect unit-height horizontal plane and undo normalized ENU drift.
    v=ray.copy()
    v[:,:2]-=ray[:,2,None]*wind
    projected,valid=lens.project(v+lens.eye)
    assert valid.all()
    return ((projected+.5)*scale-.5).astype('f')

def detail(a):
    y=a.astype('f')
    return cv2.GaussianBlur(y,(0,0),1.8)-cv2.GaussianBlur(y,(0,0),11.)

def response(images,lens,sun,wind):
    base,last=map(detail,images)
    pixels,ray=sky_rays(lens,base.shape[1],sun)
    # Keep an equal support region for all three hypotheses and avoid
    # reading the border of either cropped raster during remapping.
    for sign in (1,-1):
        q=coordinates(lens,ray,sign*wind,base.shape[1]/lens.w)
        inside=((q>=2)&(q<np.array(base.shape[::-1])-3)).all(axis=1)
        pixels,ray=pixels[inside],ray[inside]
    if len(ray)<400:return dict(pixels=len(ray),judgment='insufficient high sky',
                                median_shift_px='',rms_static='',rms_wind='',rms_reversed='')
    def evaluate(sign):
        uv=coordinates(lens,ray,sign*wind,base.shape[1]/lens.w)
        # One row per sample so regions may be arbitrarily shaped.
        # OpenCV remap uses signed 16-bit row indices for all outputs.
        src=np.concatenate([cv2.remap(base,chunk.reshape(-1,1,2),None,cv2.INTER_LINEAR).reshape(-1)
                            for chunk in np.array_split(uv,1+len(uv)//16384)])
        residual=last[pixels[:,1],pixels[:,0]]-src
        return float(np.sqrt(np.mean(residual**2)))
    still,expected,opposite=[evaluate(k) for k in (0,1,-1)]
    delta=coordinates(lens,ray,wind,base.shape[1]/lens.w)-pixels
    span=np.linalg.norm(delta,axis=1)
    if np.max(span)<.01:judgment='stationary' if still<.15 else 'control variation'
    else:judgment='consistent' if expected<min(still,opposite)*.92 else 'inconclusive'
    return dict(pixels=len(ray),judgment=judgment,median_shift_px=round(float(np.median(span)),3),
        rms_static=round(still,4),rms_wind=round(expected,4),rms_reversed=round(opposite,4))

def calibration(d):
    cam=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),1,True)
    az,el=np.radians([d['weather']['sun_azimuth'],d['weather']['sun_elevation']])
    sun=np.array([np.sin(az)*np.cos(el),np.cos(az)*np.cos(el),np.sin(el)])
    return cam,sun

def test():
    trial=read(ROOT/'T2_light1_2350/00_B739_outbound/trial.json')
    trial['lenses']['cam1'].update(fov=50.,f_px=trial['edge']*.5/np.tan(np.radians(25)))
    lens,sun=calibration(trial)
    shape=(lens.h,lens.w)
    y,x=np.indices(shape)
    ray,_=lens.rays(np.stack((x,y),axis=-1))
    wind=np.array([.013,.03])
    def profile(shift):
        world=ray[:,:,:2]/np.maximum(.10,ray[:,:,2,None])-shift
        return (95+10*np.sin(32*world[:,:,1])+6*np.cos(19*world[:,:,0])).astype('f')
    pair=[profile(0),profile(wind)]
    assert response([pair[0],pair[0]],lens,sun,wind*0)['judgment']=='stationary'
    for w,answer in [(wind,'consistent'),(-wind,'inconclusive'),(wind*0,'control variation')]:
        r=response(pair,lens,sun,w)
        print(r)
        assert r['judgment']==answer

def assess(folder,films):
    d=read(folder/'trial.json')
    lens,sun=calibration(d)
    mode=int(folder.parent.name[-1])
    log=np.genfromtxt(folder/'timestamps.csv',names=True,delimiter=',')
    if mode:
        shift=np.genfromtxt(folder/'cloud_shift.csv',delimiter=',',skip_header=1)
        assert np.allclose(log['capture'],shift[:,0],rtol=0,atol=1e-6)
        offsets=shift[:,1:]
        expected=np.array([4,9])*(1 if mode==1 else -1)
        assert np.all((offsets[-1]-offsets[0])*expected>0)
    else:offsets=np.zeros((len(log),2))
    for encoded in range(1+films):
        if encoded:
            pair,serial=film_endpoints(folder)
            idx=np.searchsorted(log['serial'],serial)
            assert np.array_equal(log['serial'][idx],serial)
        else:
            pair=endpoints(folder,lens.h)
            idx=[0,-1]
        drift=offsets[idx[1]]-offsets[idx[0]]
        row=dict(trial=folder.parent.name,actor=d['actor'],source='film' if encoded else 'native',
                 fps=round(d['stats']['delivery_fps'],2),**response(pair,lens,sun,drift))
        yield row

if __name__=='__main__':
    if '--test' in sys.argv:test()
    else:
        rows=[]
        for run in sorted(ROOT.glob('X4_direct*')):
            if read(run/'state.json',{}).get('stage')!='complete':continue
            for folder in sorted(run.glob('*_outbound')):
                for row in assess(folder,'--films' in sys.argv):
                    print(*row.values())
                    rows.append(row)
        if rows:export('skyflow.csv',rows)
