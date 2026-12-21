"""Measure broad PSF wing around the projected sun using native credited images."""
from lamp_check import lens_of,axes,ROOT,np,cv2,read,export
import sys

def check_kernel():
    # Compare the bilinear fetch pairs with explicit 33-tap convolution.
    gen=np.random.default_rng(9264)
    for width in [384,576,768,1024,1280,1536]:
        sigma=min(5,max(1.5,width/256))
        x=np.arange(-16,17)
        w=np.exp(-.5*(x/sigma)**2)
        w/=w.sum()
        signal=gen.uniform(0,500,(120,33))
        ref=signal@w
        out=signal[:,16]*w[16]
        for i in range(1,16,2):
            a,b=w[16+i:18+i]
            q=b/(a+b)
            for s in (1,-1):
                out+=(a+b)*((1-q)*signal[:,16+s*i]+q*signal[:,16+s*(i+1)])
        assert abs(ref-out).max()<1.e-9
        assert abs(np.outer(w,w).sum()-1)<1.e-8
    print('Normalized kernel against explicit taps passed at six sensor widths')

def observe(path):
    p=path/'00_B739_ring'
    t=read(p/'trial.json')
    w=t['weather']
    light=axes(w['sun_azimuth'],w['sun_elevation'])[0]
    lens=lens_of(t,0)
    uv,ok=lens.project(light+lens.eye)
    assert ok
    source=cv2.imdecode(np.fromfile(p/'Camera0.png',np.uint8),1)[:lens.h].astype('f')
    luma=cv2.transform(source,np.array([[.0722,.7152,.2126]],'f'))
    y,x=np.ogrid[:lens.h,:lens.w]
    radius=np.hypot(x-uv[0],y-uv[1])
    floor=radius<20
    disk=luma[floor]
    assert disk.max()>235 and np.min(radius[luma>235])<3
    offset=float(np.percentile(luma[(radius>21)&(radius<25)],50))
    peak=luma.copy()
    zone=(radius<3)
    excess=np.maximum(peak[zone]-offset,0)
    assert excess.sum()>0
    delta=np.stack([(x-uv[0]).repeat(lens.h,axis=0)[zone],(y-uv[1]).repeat(lens.w,axis=1)[zone]])
    centroid=np.linalg.norm((delta@excess)/excess.sum())
    rows=[]
    for a,b in [(0,2),(2,5),(5,9),(9,15),(15,20)]:
        mask=(radius>=a)&(radius<b)
        rows.append(dict(run=path.name,disk_ev=t.get('disk_ev',0),share=t.get('veil',0),inner_px=a,outer_px=b,
            sun_x=round(float(uv[0]),2),sun_y=round(float(uv[1]),2),
            mean=round(float(luma[mask].mean()),3),excess=round(float(luma[mask].mean())-offset,3),
            sun_over_245=int((disk>=245).sum()),core_centroid_error_px=round(float(centroid),3),
            outside_luma=round(offset,3),fps=round(t['stats']['delivery_fps'],3)))
    return rows

if __name__=='__main__':
    check_kernel()
    if '--test' in sys.argv:print(observe(ROOT/'N3_eye1024_0')[0])
    else:
        rows=[]
        for p in sorted([*ROOT.glob('E4_wing*'),*ROOT.glob('E5_disk*')]):
            if read(p/'state.json',{}).get('stage')=='complete':rows.extend(observe(p))
        if rows:export('veil.csv',rows)
        for r in rows:print(*r.values())
