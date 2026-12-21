"""A320neo rotor illumination, evaluated in the exact projected engine regions.
Only poses and airframe stations are used. These samples also include the spinner,
any occlusion, exposure and codec effects. No image search or alignment.
"""
from film_detail import Fleet,ROOT,read,np,cv2,export,axes,lens_of
from pathlib import Path
import sys
def positions():
    parts=read(Path(__file__).resolve().parent/'Data/articulation.json')['A320neo']['parts']
    return np.array([parts[k]['pivot'] for k in ('RotorL','RotorR')])*[-.01,.01,.01]

def evaluate(p,fleet):
    trial=read(p/'trial.json')
    film=read(p/'film.json')
    assert trial['actor']=='A320neo' and film['camera_indices']==[0]
    cam=lens_of(trial,0)
    assert film['size'][0]==cam.w
    stamps=np.genfromtxt(p/'timestamps.csv',delimiter=',',names=True)
    times=dict(zip(stamps['serial'],stamps['scene_s']))
    coords=positions()
    capture=cv2.VideoCapture(str(p/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    assert capture.isOpened()
    rows=[]
    try:
        for idx,serial in enumerate(film['serials']):
            assert capture.grab()
            if idx%10:continue
            ok,frame=capture.retrieve()
            assert ok
            gray=cv2.cvtColor(frame[:cam.h],cv2.COLOR_BGR2GRAY)
            pose=fleet.at(float(times[serial]))['A320neo']
            centers=pose[:3]+coords@axes(*pose[3:])
            pix,visible=cam.project(centers)
            assert visible.all()
            radius=cam.f*.96/np.linalg.norm(centers-cam.eye,axis=1)
            for side,center,r in zip(('L','R'),pix,radius):
                x,y=center
                size=int(np.ceil(r*1.7))
                v,u=np.mgrid[-size:size+1,-size:size+1]
                u+=round(x)
                v+=round(y)
                assert u.min()>=0 and v.min()>=0 and u.max()<cam.w and v.max()<cam.h
                norm=np.hypot(u-x,v-y)/r
                interior=gray[v,u][(norm>.27)&(norm<.84)]
                rim=gray[v,u][(norm>1.11)&(norm<1.37)]
                assert min(interior.size,rim.size)>12
                rows.append(dict(run=p.parent.name,case=p.name,frame=idx,side=side,
                    serial=serial,scene_s=round(times[serial],5),radius_px=round(float(r),2),
                    core=round(float(np.mean(interior)),2),rim=round(float(np.mean(rim)),2),
                    rim_minus_core=round(float(np.mean(rim)-np.mean(interior)),2),
                    blade_p95=round(float(np.percentile(interior,95)),2),
                    sections=trial.get('dark_fan_sections',0),fps=round(trial['stats']['delivery_fps'],2)))
        assert not capture.grab()
    finally:capture.release()
    print(p.parent.name,len(rows),'samples',
          *[f"{k} {np.median([r[k] for r in rows]):.2f}" for k in ('radius_px','core','rim','rim_minus_core','blade_p95','fps')])
    return rows
if __name__=='__main__':
    fleet=Fleet()
    records=[]
    if '--test' in sys.argv:
        for k in ['landing','departure']:
            records.extend(evaluate(ROOT/f'A4_{k}1/01_A320neo_{k}',fleet))
        export('fan_baseline.csv',records)
    else:
        for k in ['landing','departure']:
            for i in (0,1):
                d=ROOT/f'F5_fan{i}_{k}'
                if read(d/'state.json',{}).get('stage')!='complete':continue
                rows=evaluate(d/f'00_A320neo_{k}',fleet)
                assert (rows[0]['sections']>=2)==bool(i)
                records.extend(rows)
        if records:export('fan_light.csv',records)
