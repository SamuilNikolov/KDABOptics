"""Check the apparent movement of real image features against mesh intersections.

No simulated aircraft state, report, or computed displacement seeds the tracker.
Motion consistency checks use image coordinates in the two directions only.
"""
from mount_run import out,save_json,read_json
from optics import lens_from_record
from study_images import image,lens_image
from sightline import inspect,tiles,bvh,trace
from fisheye_gallery import Plate,Image,teal,ink,pale,gold
import cv2,numpy as np,sys

max_range=120.
def scene():
    for key in ('micaplex','forecourt','park','surface_campus','canopy','branches','Scenic/eastern'):
        p,f,uv,tex,_=inspect(tiles/(key+'.glb'))
        alpha=np.ascontiguousarray(tex[:,:,3]) if tex.shape[2]==4 else np.empty((0,0),'B')
        tri,tree=bvh(p,f)
        yield key,p,tri,uv,alpha,tree

def measurements(a,b):
    config=[]
    for name in [a,b]:
        entry=read_json(out/name/'00.json')
        config.append(entry['calibration'])
    assert all(c['edge']==1024 for c in config)
    assert config[0]['weather']==config[1]['weather']
    first=[lens_from_record(config[0],i) for i in range(6)]
    second=[lens_from_record(config[1],i) for i in range(6)]
    for l,r in zip(first,second):
        np.testing.assert_allclose(l.R,r.R,atol=1e-6)
        np.testing.assert_allclose(l.eye,first[0].eye,atol=.0001)
        assert abs(l.f-r.f)<.0001
    captures=[]
    for name in [a,b]:
        # Temporal median removes most moving aircraft and moving shadows.
        stack=[cv2.cvtColor(image(out/name/f'{j:02d}.png')[0],cv2.COLOR_BGR2GRAY) for j in [0,7,14,21,28]]
        captures.append(np.median(np.stack(stack),axis=0).astype('uint8'))
    eye=first[0].eye
    trials=[]
    source=[];quality=[]
    for i,(l,r) in enumerate(zip(first,second)):
        one,two=[lens_image(x,i) for x in captures]
        use=np.zeros_like(one)
        cv2.circle(use,(512,512),490,255,-1)
        p=cv2.goodFeaturesToTrack(one,maxCorners=4000,qualityLevel=.002,minDistance=5,
                                      mask=use,blockSize=5)
        opts=dict(winSize=(13,13),maxLevel=2,
                  criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,30,.005))
        q,ok,err=cv2.calcOpticalFlowPyrLK(one,two,p,None,**opts)
        back,rev,_=cv2.calcOpticalFlowPyrLK(two,one,q,None,**opts)
        # Gate on forward-backward reversibility and in-gate texture only.
        reliable=(ok&rev).ravel().astype(bool)&(np.linalg.norm(p-back,axis=2).ravel()<=.25)
        reliable&=(np.linalg.norm(q[:,0]-l.center,axis=1)<500)
        rays,valid=l.rays(p[:,0])
        assert np.all(valid)
        ids=np.full(len(p),i,'i')
        trials.append((rays,p[:,0],q[:,0],ids,reliable))
    rays,p,q,ids,reliable=[np.concatenate(seq) for seq in zip(*trials)]
    distance=np.full(len(p),max_range)
    hits=np.zeros(len(p),'i')
    labels=['distant']
    for tag,*geom in scene():
        trace(eye,rays,distance,hits,len(labels),*geom)
        labels.append(tag)
    predicted=np.zeros_like(p)
    for i,lens in enumerate(second):
        sel=ids==i
        uv,valid=lens.project(eye+rays[sel]*distance[sel,None])
        assert np.all(valid)
        predicted[sel]=uv
    dp=predicted-p;obs=q-p
    expected=np.linalg.norm(dp,axis=1)
    observed=np.linalg.norm(obs,axis=1)
    error=np.linalg.norm(q-predicted,axis=1)
    pool=(hits!=0)&(expected>=.35)
    valid=pool&reliable
    outdata={}
    def stats(use):
        return dict(n=int(use.sum()),passing=int((use&reliable).sum()),
            miss_if_static_px=np.percentile(observed[use&reliable],[50,95]).tolist(),
            anticipated_px=np.percentile(expected[use&reliable],[50,95]).tolist(),
            residual_px=np.percentile(error[use&reliable],[50,95]).tolist(),
            projection_ratio=float(np.median((obs*dp).sum(1)[use&reliable]/np.maximum(expected[use&reliable]**2,.00001))))
    outdata['all']=stats(pool)
    outdata['geometry']={k:stats(pool&(hits==j)) for j,k in enumerate(labels) if np.any(valid&(hits==j))}
    outdata['eyes']={f'cam{j}':stats(pool&(ids==j)) for j in range(6) if np.any(valid&(ids==j))}
    print(a,b,outdata['all'],flush=True)
    print({k:(r['passing'],r['residual_px']) for k,r in outdata['geometry'].items()})
    key=a+'_'+b
    save_json(out/(key+'.json'),outdata)
    np.savez_compressed(out/(key+'.npz'),p=p,q=q,ids=ids,hits=hits,distance=distance,predicted=predicted,valid=valid,reliable=reliable)
    return outdata

if __name__=='__main__':
    cv2.setNumThreads(2)
    measurements(*sys.argv[1:])
