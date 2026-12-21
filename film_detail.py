"""Validate first displayed video images against the exact same uncompressed serial.
Sample the coded Y plane directly so decoder window colour conversion cannot
contaminate comparisons. Only authored pose and intrinsics determine the ROI.
"""
from lamp_check import Fleet,ROOT,np,cv2,read,export,lens_of,axes
from shadow_validation import mesh
from functools import lru_cache
import subprocess,sys
model=lru_cache(maxsize=5)(mesh)
cv2.setNumThreads(1)

def first_image(path,size):
    width,height=size
    result=subprocess.run(['ffmpeg','-v','error','-nostdin','-threads','1','-i',str(path),'-frames:v','1',
        '-filter_threads','1','-vf','extractplanes=y','-f','rawvideo','-pix_fmt','gray','pipe:1'],
        stdout=subprocess.PIPE,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    raw=np.frombuffer(result.stdout,np.uint8).reshape(height,width)
    return (raw.astype('f')-16)*(255./219.)

def audit(path,fleet):
    trial=read(path/'trial.json')
    film=read(path/'film.json')
    if not film:return
    actor=trial['actor']
    stamps=np.genfromtxt(path/'timestamps.csv',delimiter=',',names=True,max_rows=1)
    assert int(stamps['serial'])==film['serials'][0]
    pose=fleet.at(float(stamps['scene_s']))[actor]
    points=pose[:3]+model(actor)[0]@axes(*pose[3:])
    frame=first_image(path/'Live.mp4',film['size'])
    ids=film['camera_indices']
    assert ids in ([0],[0,1])
    for i in ids:
        cam=lens_of(trial,i)
        src=cv2.imdecode(np.fromfile(path/('StartContext.png' if i else 'Start.png'),np.uint8),1)
        off=0 if i else (cam.w-cam.h)//2
        src=src[off:off+cam.h]
        assert src.shape==(cam.h,cam.w,3)
        if len(ids)==2:
            assert film['size'][0]==1936 and abs(cam.w/cam.h-16/9)<.001
            x=16+960*i
            decoded=frame[96:627,x:x+944]
            src=cv2.resize(src,(944,531),interpolation=cv2.INTER_AREA)
        else:decoded=frame[:cam.h,:cam.w]
        ref=cv2.transform(src.astype('f'),np.array([[.0722,.7152,.2126]],'f'))
        uv,seen=cam.project(points)
        shape=np.array(decoded.shape[::-1])
        limits=(np.stack((uv.min(0),uv.max(0)))+.5)*shape/[cam.w,cam.h]-.5
        lo=np.maximum(np.floor(limits[0]-4),0).astype(int)
        hi=np.minimum(np.ceil(limits[1]+5),shape).astype(int)
        delta=decoded-ref
        psnr=lambda d:round(float(-10*np.log10(max(np.mean(d*d),1e-9)/(255.**2))),2)
        fine=lambda a:a-cv2.GaussianBlur(a,(9,9),1.5)
        values=dict(run=path.parent.name,take=path.name,eye=i,serial=film['serials'][0],
                    source_width=cam.w,display_width=decoded.shape[1],first_frame_psnr_db=psnr(delta),
                    vertices_inside_pct=round(100*seen.mean(),2),roi_psnr_db='',highpass_gain_pct='',residual_sd='')
        if seen.mean()>.995 and (hi-lo>10).all():
            rect=np.s_[lo[1]:hi[1],lo[0]:hi[0]]
            a=fine(ref)[rect]
            b=fine(decoded)[rect]
            if a.std()>.25:
                gain=(a*b).sum()/(a*a).sum()
                values.update(highpass_gain_pct=round(100*float(gain),2),
                              residual_sd=round(float(np.std(b-gain*a)),3))
            values.update(roi_psnr_db=psnr(delta[rect]))
        yield values

def run():
    rows=[]
    fleet=Fleet()
    for kind in sys.argv[1:] or ['P3_full','P4_pair','A4_','M4_','M6_','M7_','C5_vis']:
        for run in sorted(ROOT.glob(kind+'*')):
            if read(run/'state.json',{}).get('stage')!='complete':continue
            for p in sorted(run.glob('*/trial.json')):
                rows.extend(audit(p.parent,fleet))
            group=[r for r in rows if r['run']==run.name]
            for i in (0,1):
                keep=[r for r in group if r['eye']==i]
                if not keep:continue
                print(run.name,i,len(keep),*[round(float(np.median(v)),2) if (v:=[r[k] for r in keep if r[k]!='']) else '-'
                    for k in ('first_frame_psnr_db','roi_psnr_db','highpass_gain_pct','residual_sd')])
    if rows:export('film_detail.csv',rows)
if __name__=='__main__':run()
