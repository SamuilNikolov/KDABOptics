"""Independent image-space reference for the optional optical response.
Invert quantized sRGB, leave out saturated footprints and compare all remaining
in-gate channels, including silhouettes and the circular perimeter.
"""
from response_capture import out,tests,lens_image,read_json,np,save_json,zero,zlib
from optics import lens_from_record
from study_images import image
import cv2

def invert(bgr):
    u=bgr.astype('f')/255.
    q=np.where(u<.04045,u/12.92,((u+.055)/1.055)**2.4)
    b=.03-.59*q
    a=2.51-2.43*q
    return (np.sqrt(b*b+.56*q*a)-b)/(.2e1*a)

def develop(x):
    q=np.minimum(1,x*(2.51*x+.03)/(x*(2.43*x+.59)+.14))
    return np.rint(255*np.where(q<.0031308,12.92*q,1.055*q**(1/2.4)-.055)).astype(np.uint8)

def response(bgr,lens,values):
    center,rim,loss,shift=values
    n=lens.w
    y,x=np.indices((n,n),'f')
    gate=min(lens.radius,lens.rgrid[-1])
    ux=(x-float(lens.center[0]))/float(gate)
    uy=(y-float(lens.center[1]))/float(gate)
    r2=ux*ux+uy*uy
    norm=np.minimum(1,r2)
    light=invert(bgr)*np.exp2(-loss*norm)[:,:,None]
    if center or rim:
        # Symmetric 11-tap Gaussian at each destination's squared radius.
        sigma=center+(rim-center)*norm
        variance=np.maximum(sigma*sigma,1e-6)
        weights=[np.exp((-d*d*.5)/variance)[:,:,None] for d in range(1,6)]
        divisor=1+2*sum(weights)
        for axis in (1,0):
            tmp=light.copy()
            for d,w in enumerate(weights,1):
                for direction in (-1,1):
                    take=np.arange(n)+d*direction
                    tmp+=w*np.take(light,take,axis=axis,mode='clip')
            light=tmp/divisor
    for k,s in [(0,shift),(2,-shift)]:
        if s:
            light[:,:,k]=cv2.remap(light[:,:,k],x+s*ux,y+s*uy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    black=r2>(1+np.sqrt(.5)/gate)**2
    light[black]=0
    sat=cv2.dilate(np.uint8(bgr.max(axis=2)==255),np.ones((17,17),'uint8'))
    return develop(light),((sat==0)&(r2<=1)),black

def check():
    bench=out/'Bench'
    session=read_json(bench/'run.json')
    results={}
    baseline=image(bench/'reference.png')[0]
    assert np.array_equal(develop(invert(baseline)),baseline)
    for label,spec in tests.items():
        actual=image(bench/(label+'.png'))[0]
        item=session['frames'][label]
        assert zlib.crc32(actual)==item['crc']
        stats=[]
        for i,config in enumerate(spec):
            ref=lens_image(baseline,i)
            test=lens_image(actual,i)
            if config==zero:
                assert np.array_equal(ref,test),(label,i,np.count_nonzero(ref!=test))
                stats.append(dict(identical=True))
                continue
            lens=lens_from_record(item['meta'],i)
            expected,keep,black=response(ref,lens,config)
            assert not np.any(test[black]),(label,i)
            errors=cv2.absdiff(expected,test)[keep]
            changed=cv2.absdiff(ref,test)[keep]
            row=dict(eye=i,field=lens.spec['fov'],checked=int(keep.sum()),black=int(black.sum()),
                mean_error=float(errors.mean()),p99=float(np.percentile(errors,99)),peak=int(errors.max()),
                altered=int(np.any(changed>0,axis=1).sum()),strength=float(changed.mean()))
            assert row['checked']>250000 and row['altered']>500,(label,row)
            print(label,i,round(row['mean_error'],3),row['p99'],row['peak'],row['altered'],flush=True)
            stats.append(row)
        results[label]=stats
    save_json(out/'check.json',results)
    all_results=[q for test in results.values() for q in test if 'p99' in q]
    assert len(all_results)==19 and max(q['p99'] for q in all_results)<=2
    assert max(q['mean_error'] for q in all_results)<.7
    print('Independent reference passed',len(all_results),'active lenses and',36-len(all_results),'unaltered views.')
if __name__=='__main__':check()
