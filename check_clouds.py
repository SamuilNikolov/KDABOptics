"""Cross-face discontinuity tests for existing 768 px fisheye captures."""
from verify_clouds import out
from sitegeo import read_json,save_json,np
from study_images import image,lens_image
from optics import Lens

def offsets(edge=768):
    rig=read_json('Data/rig.json')
    for i,cam in enumerate(rig['cameras']):
        lens=Lens(rig,cam)
        scale=lens.w/edge
        y,x=np.mgrid[:edge,:edge]
        rays,valid=lens.rays((np.stack([x,y],axis=2)+.5)*scale-.5)
        sky=valid&(rays[:,:,2]>.13)&(np.hypot(x-(edge-1)/2,y-(edge-1)/2)<edge/2-4)
        major=np.argmax(abs(rays),axis=2)
        for u,v in [(1,0),(0,1)]:
            near=lambda a:np.roll(a,(-v,-u),axis=(0,1))
            mask=sky&near(sky)&(major!=near(major))
            r,c=np.where(mask)
            yield i,r,c,r+v,c+u

def inspect(folder,locations):
    samples=[]
    for n in range(6):
        bgr,_=image(folder/f'{n}.png')
        if n==0:first=bgr
        if n==5:assert np.array_equal(bgr,first)
        jumps=[]
        for i,y,x,r,c in locations:
            face=lens_image(bgr,i)
            jumps.append(abs(face[y,x].astype('i')-face[r,c]).max(1))
        v=np.concatenate(jumps)
        assert len(jumps)==12 and min(map(len,jumps))>500
        samples.append(dict(stage=n,n=len(v),mean=float(v.mean()),p95=float(np.percentile(v,95)),
                            p99=float(np.percentile(v,99)),above_25=int((v>25).sum())))
    print(folder.name,[(round(q['mean'],2),q['p99'],q['above_25']) for q in samples])
    save_json(folder/'seams.json',samples)
    return samples

if __name__=='__main__':
    locations=list(offsets())
    initial=inspect(out/'test',locations)
    revised=inspect(out/'tuned',locations)
    assert max(q['above_25'] for q in revised)<.1*max(q['above_25'] for q in initial)
    assert max(q['p99'] for q in revised)<25
    change=read_json(out/'tuned/comparison.json')
    assert change[3]['pixels_above_8']>100000 and change[4]['mean']>10
