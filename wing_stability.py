"""Temporal contrast in known wing corridors. Operates on decoded footage with no detection.
Not an absolute aliasing metric. Motion, illumination, other surfaces and H.264 also contribute.
"""
from night_report import ROOT,read,export
from optical_sampling import spans
from flight import Fleet
from optics import lens_from_record,axes
import numpy as np,cv2,sys
cv2.setNumThreads(1)
def projected_grid(folder,fleet):
    trial=read(folder/'trial.json')
    film=read(folder/'film.json')
    assert film['size']==[1936,746] and film['camera_indices']==[0,1]
    lens=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),0,True)
    assert lens.model==1
    time=np.loadtxt(folder/'timestamps.csv',skiprows=1,delimiter=',')
    lookup=dict(zip(time[:,4].astype(int),time[:,3]))
    seconds=np.array([lookup[s] for s in film['serials']])
    key=trial['actor']
    poses=fleet.at(seconds)[key]
    # Restrict the measurement to the outboard wing corridor. Compare a
    # displaced band with the same horizontal sampling and projected speed.
    along=np.r_[np.linspace(-.46,-.18,60),np.linspace(.18,.46,60)]
    vertical=np.linspace(-.04,.04,15)
    band=vertical[:,None,None]
    queries=[]
    for pose in poses:
        f,r,u=axes(*pose[3:])
        height=4.7 if key in ('B739','A320neo') else 1.25
        body=pose[:3]+height*u
        region=body+spans[key]*(r*along[:,None]+band*u)
        uv,inside=lens.project(np.concatenate([region,region+u*spans[key]*.12]))
        scale=min(944/lens.w,532/lens.h)
        w,h=round(lens.w*scale),round(lens.h*scale)
        assert w==944 and h==531
        xy=(uv+.5)*[w/lens.w,h/lens.h]-.5+[16,96]
        valid=inside.all() and uv.min()>2 and uv[:,:,0].max()<lens.w-3 and uv[:,:,1].max()<lens.h-3
        queries.append(xy.astype('f') if valid else None)
    return seconds,queries

def measure(folder,fleet):
    seconds,queries=projected_grid(folder,fleet)
    vid=cv2.VideoCapture(str(folder/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    assert vid.isOpened()
    rows=[];prev=None;stamp=None
    try:
        for t,xy in zip(seconds,queries):
            ok,frame=vid.read()
            assert ok
            if t==stamp:continue
            if xy is None:
                prev=None;continue
            vals=cv2.remap(frame,xy,None,cv2.INTER_LINEAR)
            gray=cv2.cvtColor(vals,cv2.COLOR_BGR2GRAY).astype('f')
            if prev is not None and .010<t-stamp<.067:
                change=abs(gray-prev)
                rows.append([t-stamp,change[:15].mean(),change[15:].mean(),np.percentile(change[:15],95)])
            prev,stamp=gray,t
    finally:vid.release()
    if len(rows)<10:return None
    dt,wing,control,tail=np.array(rows).T
    return dict(run=folder.parent.name,take=folder.name,pairs=len(rows),
                median_interval_ms=round(float(np.median(dt))*1000,2),
                mean_wing_delta=round(float(wing.mean()),3),
                mean_control_delta=round(float(control.mean()),3),
                median_wing_p95=round(float(np.median(tail)),3))

def tests():
    fleet=Fleet()
    result=[]
    for d in sorted(ROOT.glob('U_edge*')):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        for path in sorted(d.glob('*/Live.mp4')):
            value=measure(path.parent,fleet)
            if value:result.append(value)
    export('wing_stability.csv',result)
    return result
if __name__=='__main__':
    if '--measure' in sys.argv:
        for row in tests():print(row)
    else:
        fleet=Fleet()
        for p in sorted((ROOT/'L_leaf2_2050').glob('*/Live.mp4')):
            seconds,queries=projected_grid(p.parent,fleet)
            print(p.parent.name,len(queries),sum(x is not None for x in queries))
