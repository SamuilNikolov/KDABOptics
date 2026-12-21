"""Measure lamp signals at known geometric stations. No recognition or temporal alignment.
Static controls compare native uncompressed frames at the same replay clock.
For moving views, compare strobe on/off moments using actual captured timestamps.
"""
from night_report import ROOT,read,export
from optics import lens_from_record,axes
from flight import Fleet
from pathlib import Path
import re,cv2,numpy as np
cv2.setNumThreads(1)
LENGTH=dict(B739=42.1,A320neo=37.57,DA62=9.2,DA42=8.56,C172P=8.2042)

def stations():
    shader=(Path(__file__).resolve().parent/'Sim/Shaders/AircraftLights.ush').read_text()
    branches=shader.split('if(bodyM>')[1:]
    result={}
    for actor,branch in zip(LENGTH,branches,strict=True):
        body=branch.split('return 0.;')[0]
        assert LENGTH[actor]>float(body.split('f)')[0])
        mounts=re.findall(r'if\(lamp==(\d)u\) return float3\((.*?)\);',body)
        assert [int(i) for i,_ in mounts]==list(range(4 if actor.startswith('DA') else 5))
        result[actor]=np.array([[float(x) for x in row.split(',')] for _,row in mounts])
    return result

def pulse(t,key):
    size=LENGTH[key]
    phase=t*(.94+.002*size)+(size*.217)%1
    def level(q,w):
        phase_dist=abs((q+.5)%1-.5)
        u=np.clip((phase_dist-.48*w)/(.52*w),0,1)
        return 1.-u*u*(3-2*u)
    flash=level(phase,.045)
    if key=='A320neo':flash+=level(phase-.128,.038)
    return flash,level(phase-.47,.093)

def lens_of(t,i):
    return lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True)

def clock(folder,fleet,key):
    action=folder.name.split('_')[-1]
    if action=='outbound':offset=14.2 if key in ('B739','A320neo') else 14.
    else:offset=dict(land=1.,rotate=.35,climb=12.)[action]
    return fleet.event(key,'touchdown' if action=='land' else 'liftoff')+offset

def project(lens,pose,mounts):
    return lens.project(pose[:3]+mounts@axes(*pose[3:]))

def stills(paths,fleet,mounts):
    ta,tb=[read(d/'trial.json') for d in paths]
    key=ta['actor']
    assert tb['actor']==key and tb['weather']['aircraft_lamps']
    time=clock(paths[0],fleet,key)
    report=[]
    for i in (0,1):
        lens=lens_of(ta,i)
        other=lens_of(tb,i)
        assert np.allclose(lens.R,other.R,rtol=0.,atol=1e-6) and np.allclose(lens.eye,other.eye)
        assert lens.f==other.f and ta['lenses'][f'cam{i}']['ev']==tb['lenses'][f'cam{i}']['ev']
        imgs=[cv2.imdecode(np.fromfile(p/f'Camera{i}.png',np.uint8),1)[:lens.h] for p in paths]
        delta=imgs[1].astype('i')-imgs[0].astype('i')
        support=np.zeros(delta.shape[:2],'u1')
        strengths=[]
        for k,pose in fleet.at(time).items():
            uv,valid=project(lens,pose,mounts[k])
            for j,xy in enumerate(uv):
                if not valid[j]:continue
                x,y=np.rint(xy).astype(int)
                cv2.circle(support,(x,y),9,255,-1)
                if k==key:strengths.append(int(delta[max(0,y-4):y+5,max(0,x-4):x+5].max()))
        alpha=delta.max(axis=2)
        flash,beacon=pulse(time,key)
        report.append(dict(source=paths[1].parent.name,take=paths[1].name,eye=i,time=round(time,4),
            test_flash=round(flash,3),test_beacon=round(beacon,3),positive_5=int((alpha>5).sum()),
            away_positive_5=int(((alpha>5)&(support==0)).sum()),peak_gain=int(alpha.max()),
            min_change=int(delta.min()),max_near_actor=max(strengths,default=0),
            fps_before=round(ta['stats']['delivery_fps'],2),fps_after=round(tb['stats']['delivery_fps'],2)))
    return report

def motion(path,fleet,mounts):
    t=read(path/'trial.json')
    key=t['actor']
    film=read(path/'film.json')
    stamps=np.loadtxt(path/'timestamps.csv',delimiter=',',skiprows=1)
    assert film['size'][0]==1936 and t['edge']==1280
    seconds=dict(zip(stamps[:,4].astype(int),stamps[:,3]))
    times=np.array([seconds[s] for s in film['serials']])
    pulses,_=pulse(times,key)
    lens=lens_of(t,0)
    poses=fleet.at(times)[key]
    assert len(poses)==len(times)
    video=cv2.VideoCapture(str(path/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,2])
    trace=[]
    for n,(xyz,level) in enumerate(zip(poses,pulses)):
        ok,image=video.read()
        assert ok
        if n and film['serials'][n]==film['serials'][n-1]:continue
        uv,valid=project(lens,xyz,mounts[key][:2])
        for j,v in enumerate(valid):
            if not v:continue
            x,y=np.round([16,96]+(uv[j]+.5)*944/1280-.5).astype(int)
            if not (22<=x<954 and 102<=y<621):continue
            zone=image[y-5:y+6,x-5:x+6]
            yy=cv2.cvtColor(zone,cv2.COLOR_BGR2GRAY)
            trace.append((n,j,level,int(yy[3:8,3:8].max())-float(np.median(yy))))
    video.release()
    out=[]
    for side in [0,1]:
        on=[q for q in trace if q[1]==side and q[2]>.75]
        off=[q for q in trace if q[1]==side and q[2]==0]
        if not on or not off:continue
        a=float(np.median([r[3] for r in on]));b=float(np.median([r[3] for r in off]))
        out.append(dict(run=path.parent.name,take=path.name,tip=side,on_samples=len(on),off_samples=len(off),
          on_contrast=a,off_contrast=b,difference=a-b,example_s=round(max(on,key=lambda r:r[3])[0]/30,3)))
    return out

if __name__=='__main__':
    mounts=stations()
    fleet=Fleet()
    rows=[];live=[]
    import sys
    if '--test' in sys.argv:
        print(motion(ROOT/'O_mow0_2050/00_B739_rotate',fleet,mounts))
    for prefix,hour in [(q,h) for q in ('T2_light','T3_clean') for h in (2050,2270,2350)]:
        for src in sorted((ROOT/f'{prefix}0_{hour}').glob('*/trial.json')):
            pair=src.parent,ROOT/f'{prefix}1_{hour}'/src.parent.name
            if not (pair[1]/'trial.json').is_file():continue
            rows.extend(stills(pair,fleet,mounts))
            if '--films' in sys.argv and (pair[1]/'film.json').is_file() and read(pair[1].parent/'state.json',{}).get('stage')=='complete':
                for p in pair:live.extend(motion(p,fleet,mounts))
    if rows:export('lamp_placement.csv',rows)
    if live:export('lamp_flashes.csv',live)
    for r in rows:print(*r.values())
