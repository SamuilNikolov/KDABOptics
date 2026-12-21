"""Compare jitter between matched calibration stills. Not a turbulence calibration."""
from wet_registration import load,ROOT,read,export,np,cv2,lens_from_record
cv2.setNumThreads(1)

def flow(a,b,region):
    pts=cv2.goodFeaturesToTrack(a,900,.005,5,mask=region.astype('uint8'),blockSize=5)
    if pts is None:return np.zeros(0)
    args=dict(winSize=(9,9),maxLevel=0,criteria=(cv2.TERM_CRITERIA_COUNT|cv2.TERM_CRITERIA_EPS,20,.001))
    nxt,m,e=cv2.calcOpticalFlowPyrLK(a,b,pts,None,**args)
    orig,n,f=cv2.calcOpticalFlowPyrLK(b,a,nxt,None,**args)
    ok=(m[:,0]>0)&(n[:,0]>0)&(np.linalg.norm((orig-pts)[:,0],axis=1)<.15)
    return np.linalg.norm((nxt-pts)[ok,0],axis=1)

def run():
    rows=[]
    for p in sorted((ROOT/'W_heat0').glob('*/trial.json')):
        d=read(p)
        for i in (0,1):
            cam=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),i,True)
            a=load(p.parent,i,cam.h).astype('uint8')
            y,x=np.ogrid[:cam.h,:cam.w]
            for strength in (45,90):
                folder=ROOT/f'W_heat{strength}'/p.parent.name
                w=read(folder/'trial.json')
                if not w or not (folder/f'Camera{i}.png').exists():continue
                c=lens_from_record(dict(edge=w['edge'],cameras=w['lenses']),i,True)
                assert np.allclose(cam.eye,c.eye) and np.allclose(cam.R,c.R) and np.isclose(cam.f,c.f)
                b=load(folder,i,c.h).astype('uint8')
                for region,mask in [('center',(abs(x-cam.w/2)<95)&(abs(y-cam.h/2)<65)),
                    ('scene',(abs(x-cam.w/2)>120)&(abs(y-cam.h/2)<180))]:
                    shift=flow(a,b,mask)
                    if len(shift)<6:continue
                    med,p95=np.percentile(shift,[50,95])
                    rows.append(dict(shot=p.parent.name,camera=i,hfov_deg=round(np.degrees(2*np.arctan(cam.w*.5/cam.f)),2),
                        strength_urad=strength,region=region,features=len(shift),median_px=round(float(med),4),
                        p95_px=round(float(p95),4),fps=round(w['stats']['delivery_fps'],2)))
    export('shimmer.csv',rows)
    print(len(rows),'matched regions')
    for r in rows:
        if r['camera']==0 and r['region']=='center':print(*r.values())
if __name__=='__main__':run()
