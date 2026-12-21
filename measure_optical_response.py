"""Compare matched simulated optics using source snapshots and frame times. No recognition."""
import numpy as np, cv2, sys
from night_compare import compare
from night_report import export,ROOT,read
cv2.setNumThreads(1)
def sky_luma(case,cam):
    frame=cv2.imdecode(np.fromfile(case/f'Camera{cam}.png',np.uint8),1)
    assert frame.shape[1]==1280 and frame.shape[0]>=720
    # Fixed central upper field, above the static aircraft pose and horizon.
    y=cv2.cvtColor(frame[38:162,240:1040],cv2.COLOR_BGR2GRAY).astype('f')
    # Diagonal Haar detail suppresses the smooth radiance gradient of the sky.
    hh=(y[::2,::2]-y[1::2,::2]-y[::2,1::2]+y[1::2,1::2])*.5
    return float(np.mean(y)),float(np.std(hh))
def pairs():
    a=ROOT/'F_close_1';b=ROOT/'F_close_4'
    for d in [a,b]:assert read(d/'state.json')['stage']=='complete'
    out=[]
    for c in sorted(a.glob('*/trial.json')):
        e=b/c.parent.name
        trial=[read(d/'trial.json') for d in (c.parent,e)]
        x,y=trial
        assert x['actor']==y['actor']
        for key in ('sun_lux','sun_azimuth','sun_elevation','fog_density'):
            assert abs(x['weather'][key]-y['weather'][key])<.01
        samples=[]
        for d in (c.parent,e):
            t=np.loadtxt(d/'timestamps.csv',delimiter=',',skiprows=1)
            film=read(d/'film.json')
            lookup=dict(zip(t[:,4].astype(int),t[:,3]))
            samples.append(np.array([lookup[i] for i in film['serials']]))
        delta=abs(samples[0][:,None]-samples[1][None,:]).min(1)
        for i in range(2):
            eyes=[r['lenses'][f'cam{i}'] for r in trial]
            for key in ('forward','up','right','enu','fov','ev','height','f_px','projection','fit'):
                assert np.allclose(eyes[0][key],eyes[1][key],rtol=0,atol=1e-5)
            assert eyes[0]['electrons']==0 and eyes[1]['electrons']==12500
            for j,d in enumerate([c.parent,e]):
                luma,rms=sky_luma(d,i)
                eye=eyes[j];stats=trial[j]['stats']
                out.append(dict(take=d.parent.name,plane=x['actor'],camera=i,field_deg=eye['fov'],
                    sigma_center_px=round(eye['sigma_center_px'],3),sigma_rim_px=round(eye['sigma_rim_px'],3),
                    fringe_px=round(eye['fringe_px'],3),electrons=eye['electrons'],read_e=round(eye['read_e'],3),
                    sky_mean_8bit=round(luma,3),sky_haar_std_8bit=round(rms,4),
                    nearest_time_p95_ms=round(float(np.percentile(delta,95)*1000),3),
                    fps=round(stats['delivery_fps'],3),p95_age_ms=round(stats['p95_age_ms'],2),
                    held=read(d/'film.json')['held_slots']))
    assert len(out)==20
    export('response.csv',out)
    for tag in ['F_close_1','F_close_4']:
        print(tag,{k:round(float(np.median([r[k] for r in out if r['take']==tag])),3)
                   for k in ['fps','sky_mean_8bit','sky_haar_std_8bit','nearest_time_p95_ms']})
if __name__=='__main__':
    pairs()
    if '--film' in sys.argv:
        compare('F_close_4','Response','F_close_1',('A   /   0.35 PX CENTER BLUR    +    NO ADDED SENSOR NOISE',
                   'B   /   0.62 PX CENTER BLUR    +    12500 ELECTRONS    +    2.3 ELECTRONS READ NOISE'))
