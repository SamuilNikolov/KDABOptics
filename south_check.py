"""Compare the south canopy along matched observer bearings, including the DA42 close-up.
The two lenses are measured separately because their angular sample pitch differs.
"""
from night_report import ROOT,read,export
from optics import np,lens_from_record
import cv2
cv2.setNumThreads(1)

def profile(path,idx,start,end):
    t=read(path/'trial.json')
    cam=lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),idx,True)
    assert (cam.w,cam.h)==(1280,720)
    image=cv2.imdecode(np.fromfile(path/f'Camera{idx}.png',np.uint8),0)[:cam.h].astype(np.float32)
    da=np.degrees(1./cam.f)
    az,el=np.meshgrid(np.radians(np.arange(start,end,da)),np.radians(np.arange(.47,-.60,-da)))
    rays=np.stack([np.cos(el)*np.sin(az),np.cos(el)*np.cos(az),np.sin(el)],-1)
    uv,_=cam.project(cam.eye+rays*2400)
    assert (uv>1).all() and (uv<[cam.w-2,cam.h-2]).all()
    region=cv2.remap(image,uv.astype(np.float32),None,cv2.INTER_LINEAR)
    sky=np.median(region[:max(1,round(.14/da))],axis=0)
    line=(sky-region>16).argmax(0)
    valid=(line>1)&(line<len(region)-round(.25/da))
    x=np.arange(len(line))
    interior=region[line[None,valid]+np.arange(2,round(.25/da))[:,None],x[None,valid]]
    # Local fine contrast in a fixed band, measured independently from skyline alignment.
    hf=region-cv2.GaussianBlur(region,(9,9),1.5)
    detail=hf[line[None,valid]+np.arange(2,round(.25/da))[:,None],x[None,valid]]
    n=11
    valid_windows=np.lib.stride_tricks.sliding_window_view(valid,n).all(axis=1)
    wins=np.lib.stride_tricks.sliding_window_view(line,n)[valid_windows]
    dx=np.arange(n)-n//2
    residual=wins-wins.mean(axis=1)[:,None]-np.outer(wins@dx,dx)/(dx@dx)
    assert valid.mean()>.8
    return dict(source=path.parent.name,eye=idx,start_deg=start,end_deg=end,
        valid_pct=round(100*valid.mean(),2),height_deg=round(float(.47-da*np.median(line[valid])),3),
        straight_pct=round(100*(residual.std(axis=1)<.48).mean(),2),fine_rms=round(float(detail.std()),3),
        mean_luma=round(float(interior.mean()),2),fps=round(t['stats']['delivery_fps'],2))
if __name__=='__main__':
    rows=[]
    for d in [ROOT/'P3_full1280_2_1',*sorted(ROOT.glob('V4_grove*'))]:
        if read(d/'state.json',{}).get('stage')!='complete':continue
        shot=next(d.glob('*_DA42_outbound'))
        for view in [(0,214,216.8),(0,219,223),(1,201,207),(1,207,212),(1,212,217),(1,219,224)]:
            row=profile(shot,*view)
            rows.append(row)
            print(*row.values())
    export('south_check.csv',rows)
