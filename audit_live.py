"""Compare GPU output against the six independently resampled editor exposures."""
from sitegeo import *
from PIL import Image
import cv2,re
def verify():
    cap=ROOT/'Sim/Saved/Optics'
    test=ROOT/'Results'
    run=(test/'play.log').read_text(errors='replace')
    def load(stage):
        im=Image.open(cap/(stage+'.png')).convert('RGB')
        im.resize((1200,800),Image.Resampling.LANCZOS).save(test/('GPU'+stage+'.png'))
        a=np.asarray(im)
        assert a.shape[1]*2==a.shape[0]*3
        return np.stack([v for half in np.vsplit(a,2) for v in np.hsplit(half,3)])
    ref=load('Reference');moved=load('Moved')
    edge=ref.shape[1]
    y,x=np.mgrid[:edge,:edge]
    r=np.hypot(x-(edge-1)/2,y-(edge-1)/2)/(edge/2)
    valid=r<.97
    checks=[]
    for i,(a,b) in enumerate(zip(ref,moved)):
        src=np.asarray(Image.open(test/f'Capture/cam{i}.png').convert('RGB'))
        cpu=cv2.resize(src,(edge,edge),interpolation=cv2.INTER_AREA)
        err=np.abs(a[valid].astype(float)-cpu[valid])
        motion=np.max(np.abs(a.astype(float)-b),axis=2)
        checks.append(dict(camera=i,mae_rgb=float(err.mean()),p95_rgb=float(np.percentile(err,95)),
                           changed=int((motion[valid]>25).sum()),mean_reference=float(a[valid].mean()),
                           mean_replay=float(b[valid].mean()),border_max=int(a[r>1.01].max())))
    n,fps,median,p95=re.search(r'Optics QA n=(\d+) fps=([\d.]+) median=([\d.]+) p95=([\d.]+)',run).groups()
    cube=int(re.search(r'Optics GPU cube=(\d+)',run)[1])
    result=dict(edge=edge,cube=cube,n=int(n),fps=float(fps),median_ms=float(median),p95_ms=float(p95),checks=checks)
    print(json.dumps(result,indent=2))
    assert all(10<c['mean_reference']<245 and c['border_max']==0 and c['mae_rgb']<10 for c in checks)
    assert checks[0]['changed']>10 and checks[4]['changed']>edge**2*.04
    assert checks[5]['mean_replay']<checks[5]['mean_reference']-10
    result['layered']='Optics layered preview enabled' in run
    suffix='_layered' if result['layered'] else ''
    save_json(f'Results/live_{edge}_{cube}{suffix}.json',result)
if __name__=='__main__':verify()
