"""Reconcile realized lens metadata with actual UE frame pixels.
The metric is agreement under reprojection. No external lens calibration is implied.
"""
from verify_intrinsics import out
from study_images import image,lens_image,lens_from_record,read_json,np,save_json
from fisheye_gallery import Plate,ink,teal,pale,gold
from PIL import Image
import cv2,zlib

def frame(row):
    rgb=image(out/(row['tag']+'.png'))[0]
    assert zlib.crc32(rgb)==row['crc']
    return rgb

def mapping(before,after):
    # Each remap maps a pixel of the modified sensor to the reference sensor.
    uv=np.empty((after.h,after.w,2),'f')
    band=np.empty((after.h,after.w),bool)
    dark=np.empty_like(band)
    good=np.empty_like(band)
    for start in range(0,len(uv),64):
        y,x=np.mgrid[start:start+64,:after.w]
        candidate=np.stack((x,y),axis=2)
        rays,ok=after.rays(candidate)
        expected,seen=before.project(rays+before.eye)
        dist=np.linalg.norm(candidate-after.center,axis=2)
        limit=min(after.radius,after.rgrid[-1])
        block=slice(start,start+64)
        uv[block]=expected
        dark[block]=dist>limit+1
        good[block]=ok & seen & (dist<limit-2)
        band[block]=good[block]&(rays@after.R[0]>np.cos(np.deg2rad(62)))&(dist<limit-16)
    return uv,band,dark,good

def check_pixels(before,after,transform):
    uv,region,outside,inside=transform
    warp=cv2.remap(before,uv,None,cv2.INTER_LINEAR)
    assert not np.any(after[outside])
    diff=np.abs(warp.astype('i2')-after)
    a,b=(cv2.cvtColor(q,cv2.COLOR_BGR2GRAY) for q in [warp,after])
    corners=cv2.goodFeaturesToTrack(a,700,.018,12,mask=region.astype('uint8'),blockSize=7)
    assert corners is not None
    def flow(a,b,xy):
        return cv2.calcOpticalFlowPyrLK(a,b,xy,None,winSize=(19,19),maxLevel=0)
    nxt,ok,err=flow(a,b,corners)
    back,rev,_=flow(b,a,nxt)
    valid=(ok[:,0]>0)&(rev[:,0]>0)&(np.linalg.norm((back-corners)[:,0],axis=1)<.35)
    residual=np.linalg.norm((nxt-corners)[:,0],axis=1)[valid]
    return dict(whole_mae=float(diff[inside].mean()),black_samples=int(outside.sum()),
          tested=len(corners),consistent=int(valid.sum()),distance_px=np.percentile(residual,[50,95]).tolist()),residual

def report():
    rows={q['tag']:q for q in read_json(out/'run.json')['samples']}
    base=frame(rows['equidistant'])
    results={}
    for a,b in [('default','restored'),('custom','invalid')]:
        x,y=frame(rows[a]),frame(rows[b])
        diff=np.abs(x.astype('i2')-y)
        results[a+'_check']=dict(mean=float(diff.mean()),max=int(diff.max()),changed=int((diff.max(2)>0).sum()))
    board=Plate(1640,1160)
    board.head('How a lens redistributes the same scene','Same camera position, orientation, exposure and aircraft time. The four 160° lenses share a 1024 px diameter.')
    for j,key in enumerate(['equidistant','equisolid','stereographic','orthographic','custom','restored']):
        row=rows[key]
        pixels=frame(row)
        before=lens_from_record(rows['equidistant']['meta'],0)
        after=lens_from_record(row['meta'],0)
        metrics=[]
        if key not in ('equidistant','restored'):
            mapping0=mapping(before,after)
            for i in range(1 if key=='custom' else 6):
                ref=lens_from_record(rows['equidistant']['meta'],i)
                now=lens_from_record(row['meta'],i)
                assert np.allclose(ref.R,now.R) and np.allclose(ref.eye,now.eye)
                assert np.allclose([now.f,*now.center,*now.k],[after.f,*after.center,*after.k])
                metrics.append(check_pixels(lens_image(base,i),lens_image(pixels,i),mapping0))
            err=np.concatenate([m[1] for m in metrics])
            results[key]=dict(per_lens=[m[0] for m in metrics],tested=sum(m[0]['tested'] for m in metrics),
                consistent=len(err),median_p95_px=np.percentile(err,[50,95]).tolist())
            print(key,len(err),results[key]['median_p95_px'])
        x=30+540*(j%3);y=134+493*(j//3)
        label={'custom':'Offset center and fixed focal length','restored':'Restored baseline'}.get(key,key.capitalize())
        board.word(x,y,label,22,ink,True)
        board.word(x+485,y+2,str(row['meta']['cameras']['cam0']['fov'])+'°',21,teal,True,'rt')
        shot=Image.fromarray(lens_image(pixels,0)[:,:,::-1])
        board.photo(shot,x+38,y+38,404,404)
        board.word(x,y+452,f'Axis scale {np.deg2rad(after.f):.2f} px/deg     •     Center ({after.center[0]:.1f}, {after.center[1]:.1f})',17,pale)
    board.word(30,1126,'Synthetic radial models. The fifth view uses a 150° optical gate with unused sensor area. The original rig file stays unchanged.',17)
    board.im.save(out/'Profiles.png')
    print(results['default_check'],results['custom_check'])
    save_json(out/'metrics.json',results)
    for key in ('default_check','custom_check'):assert results[key]['mean']<.05
    for key in ('equisolid','stereographic','orthographic','custom'):
        r=results[key]
        assert r['consistent']>.75*r['tested'] and r['median_p95_px'][0]<.3 and r['median_p95_px'][1]<1

if __name__=='__main__':report()
