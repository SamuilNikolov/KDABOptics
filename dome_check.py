"""Cross-camera sky consistency and wind on the four 190 degree trials.
Each camera is independently rendered and developed. Equal-angle samples
at the sector bisector reduce the effect of radial exposure falloff.
"""
from skyflow_check import ROOT,read,export,calibration,detail,lens_from_record,cv2,np
import sys

def mono(p):
    im=cv2.imdecode(np.fromfile(p,np.uint8),cv2.IMREAD_GRAYSCALE)
    assert im is not None
    return im

def sample(img,uv):
    return cv2.remap(img.astype('f'),uv.astype('f').reshape(-1,1,2),None,cv2.INTER_LINEAR).ravel()

def check(p):
    t=read(p/'trial.json')
    film=read(p/'film.json')
    lens1,sun=calibration(t)
    lenses=[lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True) for i in range(6)]
    assert all(l.model==2 and l.w==l.h for l in lenses)
    assert film['camera_indices']==[0]
    e=lens1.w
    sensors=[mono(p/f'Camera{i}.png')[:e] for i in range(6)]
    assert all(a.shape==(e,e) for a in sensors)
    rows=[]
    for i,a in enumerate(lenses):
        j=(i+1)%6
        b=lenses[j]
        mid=a.R[0,:2]+b.R[0,:2]
        mid/=np.linalg.norm(mid)
        elev=np.deg2rad(np.linspace(18,75,480))
        rays=np.column_stack([np.cos(elev)[:,None]*mid,np.sin(elev)])
        rays=rays[(rays@sun)<.96]
        vals=[]
        radii=[]
        for k in [i,j]:
            l=lenses[k]
            uv,valid=l.project(l.eye+rays)
            assert valid.all() and len(uv)>=100
            radii.append(np.linalg.norm(uv-l.center,axis=1))
            vals.append(sample(sensors[k],uv))
        assert np.max(abs(radii[0]-radii[1]))<.01
        diff=np.abs(vals[0]-vals[1])
        rows.append(dict(run=p.parent.name,first=i,second=j,rays=len(rays),
            median_delta=round(float(np.median(diff)),3),p95_delta=round(float(np.percentile(diff,95)),3),
            max_delta=round(float(max(diff)),3),sky_sd=round(float(np.std(np.mean(vals,axis=0))),3)))
    log=np.genfromtxt(p/'timestamps.csv',names=True,delimiter=',')
    table=np.genfromtxt(p/'cloud_shift.csv',delimiter=',',skip_header=1)
    assert np.allclose(log['capture'],table[:,0],rtol=0,atol=1e-6)
    images=[mono(p/(s+'.png'))[:e] for s in ('Start','End')]
    shift=table[-1,1:]-table[0,1:]
    cam=lenses[0]
    # Restrict the flow check to well-supported samples away from the rim.
    def transport():
        y,x=np.mgrid[int(e*.21):int(e*.43):2,int(e*.24):int(e*.76):2]
        pix=np.column_stack([x.ravel(),y.ravel()])
        rays,ok=cam.rays(pix)
        keep=ok&(rays[:,2]>.38)&(rays@sun<.94)
        rays=rays[keep];pix=pix[keep]
        first,last=map(detail,images)
        target=last[pix[:,1],pix[:,0]]
        residuals=[]
        assert len(target)>800
        for s in (0,1,-1):
            q=rays.copy()
            q[:,:2]-=s*rays[:,2,None]*shift
            uv,good=cam.project(cam.eye+q)
            assert good.all()
            change=sample(first,uv)-target
            residuals.append(round(float(np.sqrt(np.mean(change**2))),4))
        return dict(samples=len(target),detail_sd=round(float(target.std()),3),
            rms_static=residuals[0],rms_wind=residuals[1],rms_reversed=residuals[2],
            wind_consistent=residuals[1]<min(residuals[0],residuals[2])*.92)
    cloud=t['weather']['clouds']
    return rows,dict(run=p.parent.name,edge=e,study=cloud.get('study',0),**transport(),
        max_pair_p95=max(row['p95_delta'] for row in rows),fps=round(t['stats']['delivery_fps'],2),held=film['held_slots'])

def main():
    pairs=[];summary=[]
    for p in sorted(ROOT.glob('X8_sky*')):
        if read(p/'state.json',{}).get('stage')!='complete':continue
        rows,stats=check(p/'00_B739_ring')
        pairs.extend(rows);summary.append(stats)
        print(*stats.values())
    if pairs:
        export('dome_seams.csv',pairs)
        export('dome_check.csv',summary)

if __name__=='__main__':
    if '--test' in sys.argv:print(check(ROOT/'E5_disk0/00_B739_ring')[1])
    else:main()
