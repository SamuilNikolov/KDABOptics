"""Native and delivered detail in matched control and ground regions.
In-frame measurements use observed pixel values only. Small temporal changes
in encoded static patches include H.264 error. They are not a sensor noise model.
"""
from wet_registration import ROOT,read,export,np,cv2,load,lens_from_record
import sys
cv2.setNumThreads(1)
def regions(shot):
    common=dict(sky=(389,102,846,237),runway=(560,345,723,386))
    if 'B739' in shot:
        return dict(**common,canopy=(772,602,858,683),grass=(773,465,1149,496),
            shoulder=(688,536,829,562),paved=(711,511,856,523))
    return dict(**common,canopy=(928,608,1028,680),grass=(855,478,1175,502),
            shoulder=(744,555,869,585),paved=(925,520,1110,530))

def crop(im,box,film=False):
    x,y,u,v=box
    if film:
        # Right sensor in the two-column 944 x 531 comparison plate.
        x,y,u,v=np.rint(np.array([x,y,u,v])*944/1280).astype(int)+[976,96,976,96]
    return im[y:v,x:u]

def stats(a):
    detail=a-cv2.GaussianBlur(a,(0,0),1.45)
    return [a.mean(),np.std(detail),np.abs(np.diff(a,axis=1)).mean(),np.abs(np.diff(a,axis=0)).mean()]

def temporal(folder):
    vid=cv2.VideoCapture(str(folder/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,2])
    assert vid.isOpened() and vid.get(cv2.CAP_PROP_FRAME_WIDTH)==1936
    values={k:[] for k in regions(folder.name) if k!='runway'}
    try:
        while True:
            ok,img=vid.read()
            if not ok:break
            for k in values:
                q=crop(img,regions(folder.name)[k],True)
                values[k].append(cv2.cvtColor(q,cv2.COLOR_BGR2GRAY).astype('f'))
    finally:vid.release()
    out={}
    for name,d in values.items():
        assert len(d)==read(folder/'film.json')['frames']
        a=np.stack(d)
        out[name]=[np.median([stats(p)[1] for p in a[::12]]),np.mean(np.abs(np.diff(a,axis=0))),np.percentile(a.std(0),95)]
    return out

def pair(before,after,films):
    a,b=[read(d/'trial.json') for d in [before,after]]
    if not (a and b):return []
    for i in (0,1):
        c,d=[lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True) for t in (a,b)]
        assert (c.w,c.h)==(d.w,d.h)==(1280,720)
        assert np.allclose(c.R,d.R,atol=1e-6) and np.allclose(c.eye,d.eye) and abs(c.f-d.f)<.01
    p,q=[load(d,1,720) for d in [before,after]]
    result=[]
    clips=temporal(after) if films else {}
    rnd=lambda v:round(float(v),4)
    for k,box in regions(after.name).items():
        base=crop(p,box)
        patch=crop(q,box)
        y,detail,xg,yg=stats(patch)
        film=clips.get(k)
        result.append(dict(run=after.parent.name,shot=after.name,region=k,strength=b.get('inset',0),
            mean_luma=rnd(y),control_detail=rnd(stats(base)[1]),detail=rnd(detail),
            horizontal_gradient=rnd(xg),vertical_gradient=rnd(yg),
            delta_abs_mean=rnd(abs(patch-base).mean()),delta_abs_p99=rnd(np.percentile(abs(patch-base),99)),
            encoded_detail=rnd(film[0]) if film else '',encoded_delta_frame=rnd(film[1]) if film else '',
            encoded_std_p95=rnd(film[2]) if film else '',fps=rnd(b['stats']['delivery_fps'])))
    return result

def check(films,test):
    rows=[]
    if test:
        ref=ROOT/'K2_posts1_2050'/'00_B739_rotate'
        rows=pair(ref,ref,films)
        assert len(rows)==6 and all(r['delta_abs_mean']==0 for r in rows)
    else:
        for hour in (1500,2050):
            for i,val in enumerate((0,.7,1.35)):
                baseline=ROOT/f'G3_grain0_{hour}'
                trial=ROOT/f'G3_grain{i}_{hour}'
                if read(trial/'state.json',{}).get('stage')!='complete':continue
                for shot in ('00_B739_rotate','01_A320neo_land'):
                    extra=pair(baseline/shot,trial/shot,films)
                    assert len(extra)==6 and abs(extra[0]['strength']-val)<1e-5
                    rows+=extra
        if rows:export('inset_detail.csv',rows)
    for r in rows:
        if test or r['region']=='grass':print(*r.values())
if __name__=='__main__':check('--films' in sys.argv,'--test' in sys.argv)
