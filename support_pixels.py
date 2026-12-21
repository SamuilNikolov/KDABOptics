"""Validate projected mast axes using independent camera transforms.
The comparison is made on full credited captures, no export of tile data."""
from support_stations import fit
from wet_registration import ROOT,read,export,load,lens_from_record,np,cv2
def coverage(trial,index,stations):
    c=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),index,True)
    mask=np.zeros((c.h,c.w),np.uint8)
    count=0
    for x,y,z,*_ in stations:
        uv,good=c.project(np.array([[x,y,4.4],[x,y,z-.58]]))
        if not good.any():continue
        count+=1
        a,b=np.rint(uv*16).astype(int)
        cv2.line(mask,tuple(a),tuple(b),1,1,cv2.LINE_8,4)
    return count,mask
def run():
    stations=fit()
    rows=[]
    for stamp in [1500,2050]:
        for shot in ['00_B739_rotate','01_A320neo_land']:
            p,q=[ROOT/f'K2_posts{flag}_{stamp}'/shot for flag in [0,1]]
            a,b=read(p/'trial.json'),read(q/'trial.json')
            if not b:continue
            for i in (0,1):
                n,m=coverage(b,i,stations)
                _,test=coverage(a,i,stations)
                assert np.array_equal(m,test)
                before,after=load(p,i,720),load(q,i,720)
                wide=cv2.dilate(m,np.ones((5,5),'uint8'))>0
                sky=np.zeros_like(wide)
                sky[310:355,800:]=1
                control=sky&~wide
                diff=after-before
                d=diff-np.median(diff[control])
                focus=abs(d[m>0])
                rows.append(dict(hour=stamp/100,shot=shot,camera=i,sites=n,axis_pixels=int(m.sum()),
                    mean_change=round(float(focus.mean()),3) if n else '',
                    p95_change=round(float(np.percentile(focus,95)),3) if n else '',
                    axis_over_5=int((focus>5).sum()),control_over_5=int((abs(d[control])>5).sum()),
                    fps=round(b['stats']['delivery_fps'],2)))
                print(*rows[-1].values())
    if not rows:
        d=read(ROOT/'V_wood1/00_B739_rotate/trial.json')
        n,m=coverage(d,1,stations)
        assert n==31 and m.sum()>450
        print('Projected',n,'sites',m.sum(),'axis pixels on reference frame')
    export('support_pixels.csv',rows)
if __name__=='__main__':run()
