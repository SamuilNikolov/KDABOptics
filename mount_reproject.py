"""Independent image-space aperture check by static-scene mesh reprojection.

Estimate the radius along an outward horizontal axis, without using the target's
recorded eye position until after the image loss has been minimized. Keep the
same sample pool for the full search and interpolate both compared images.
"""
import os
if __name__=='__main__':os.environ['OPENBLAS_NUM_THREADS']='1'
from mount_registration import scene,out,max_range,trace,lens_from_record,read_json,save_json,image,lens_image
from optics import axes
import cv2,numpy as np,sys

radii=np.arange(-.04,.281,.002)
def samples(c):
    # Continuous stratified positions avoid an interpolation advantage at zero.
    rng=np.random.default_rng(20261220)
    y,x=np.mgrid[450:1010:2,14:1010:2]
    grid=np.column_stack((x.ravel(),y.ravel()))+rng.random((x.size,2))
    grid=grid[np.linalg.norm(grid-511.5,axis=1)<485]
    rays=[]
    eye=np.array(c['cameras']['cam0']['enu'])
    for i in range(6):
        lens=lens_from_record(c,i)
        np.testing.assert_allclose(lens.eye,eye,atol=.00001)
        r,valid=lens.rays(grid)
        assert valid.all()
        rays.append(r)
    rays=np.vstack(rays)
    distance=np.full(len(rays),max_range)
    ids=np.zeros(len(rays),'i')
    for tag,(_, *mesh) in enumerate(scene(),1):
        trace(eye,rays,distance,ids,tag,*mesh)
    return dict(points=np.tile(grid,(6,1)),cam=np.repeat(np.arange(6),len(grid)),
                tag=ids,xyz=eye+rays*distance[:,None],distance=distance)

def median(name):
    frames=[cv2.cvtColor(image(out/name/f'{j:02d}.png')[0],cv2.COLOR_BGR2GRAY) for j in [0,7,14,21,28]]
    return np.median(np.stack(frames),axis=0).astype('f')

def sample(arr,p):
    # Flatten into short scanlines to stay below OpenCV's image-size limit.
    return np.concatenate([cv2.remap(arr,g[None].astype('f'),None,cv2.INTER_LINEAR).ravel()
                           for g in np.array_split(p,1+len(p)//28000)])
def estimate(a,b):
    c,d=[read_json(out/name/'00.json')['calibration'] for name in [a,b]]
    assert c['edge']==d['edge']==1024
    source=out/f"mesh_{int(c['cameras']['cam0']['fov'])}.npz"
    if not source.exists():np.savez_compressed(source,**samples(c))
    cache=dict(np.load(source))
    data=[median(k) for k in (a,b)]
    all_scores=[]
    for i in range(6):
        ref=lens_from_record(c,i)
        target=lens_from_record(d,i)
        np.testing.assert_allclose(ref.R,target.R,atol=1e-7)
        assert abs(ref.f-target.f)<.0001 and ref.k==target.k
        # Derive the outward direction only from cam i's optical axis.
        outward=ref.R[0].copy()
        outward[2]=0
        outward/=np.linalg.norm(outward)
        sel=(cache['cam']==i)&(cache['tag']>0)&(cache['distance']>=2.)
        xyz=cache['xyz'][sel]
        uv=cache['points'][sel]
        tag=cache['tag'][sel]
        basis=ref.R
        vec=(xyz-ref.eye)@basis.T
        step=outward@basis.T
        before,after=[lens_image(u,i) for u in data]
        # Use local contrast from only the reference view, with no matching gate.
        spread=cv2.dilate(before,np.ones((5,5),'B'))-cv2.erode(before,np.ones((5,5),'B'))
        keep=(sample(spread,uv)>8)
        # Do not move the sample pool when the aperture moves.
        for end in (radii[0],radii[-1]):
            p,valid=ref.project(xyz-outward*end)
            keep&=valid&(np.linalg.norm(p-511.5,axis=1)<509)
        top=np.flatnonzero(keep)
        vec=vec[top];tag=tag[top]
        assert len(top)>80 and not any(ref.k)
        signal=sample(before,uv[top])
        masks=[np.ones(len(top),bool),tag==1,tag==4]
        curves=[]
        for r in radii:
            w=vec-r*step
            rad=np.hypot(w[:,1],w[:,2])
            loc=ref.center+w[:,1:]*[1,-1]*(ref.f*np.arctan2(rad,w[:,0])/np.maximum(rad,1e-12))[:,None]
            err=np.abs(sample(after,loc)-signal)
            curves.append([float(err[use].sum(dtype='f8')) for use in masks])
        realized=np.dot(target.eye-ref.eye,outward)
        result=dict(camera=i,counts=list(map(np.count_nonzero,masks)),sums=curves,
                    realized_m=float(realized),fit_m=float(radii[np.argmin(np.asarray(curves)[:,0])]))
        print(i,result['counts'],round(result['fit_m'],4),round(realized,4))
        all_scores.append(result)
    totals=np.array([v['sums'] for v in all_scores]).sum(0)
    count=np.array([v['counts'] for v in all_scores]).sum(0)
    error=totals/count
    fitted=radii[error.argmin(0)]
    summary=dict(known_radius_m=float(realized),count=count.tolist(),fit_m=fitted.tolist(),at_zero=error[np.argmin(abs(radii))].tolist(),
                 at_command=error[np.argmin(abs(radii-realized))].tolist())
    print(summary)
    save_json(out/(a+'_'+b+'_radius.json'),dict(summary=summary,search_m=radii.tolist(),
             aggregate=error.tolist(),per_eye=all_scores,groups=['all','roof','campus surface']))
if __name__=='__main__':
    cv2.setNumThreads(2)
    estimate(*sys.argv[1:])
