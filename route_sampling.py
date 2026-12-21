"""Geometric sampling opportunity at 1 Hz for each whole local circuit, independent of observations."""
import csv
from airport_layout import design,names,read_json,np
from sitegeo import ROOT,save_json
from optics import Lens,axes
from airframe_pose import animation,posed_hull
from flight import Fleet
from fisheye_gallery import Plate,ink,pale,teal,gold

angles=[105,120,125,130,135,140,145,150,160,170,180,190,210]
out=ROOT/'Results/Airport'
def setup():
    # Retain only unique positions/orientations. All lenses here are equidistant.
    rig=read_json('Data/rig.json')
    specs={}
    distinct={}
    for key in names:
        slots=[]
        for c in design(key)['cameras']:
            cam=dict(yaw=c['heading'],pitch=c['pitch'],roll=c['roll'],offset_fru_m=[c['forward'],c['right'],c['up']],
                size=[1024,1024],principal_px=[511.5,511.5],fov=180,k=[0,0,0,0])
            lens=Lens(rig,cam)
            tag=tuple(np.round(np.r_[lens.eye,lens.R.ravel()],7))
            if tag not in distinct:distinct[tag]=(len(distinct),lens)
            slots.append((distinct[tag][0],c['fov']))
        if key=='ring':
            for f in angles:specs[str(f)]=[(i,f) for i,_ in slots]
        else:specs[key]=slots
    return specs,[v[1] for v in distinct.values()]

def measure():
    specs,lenses=setup()
    fleet=Fleet()
    results={}
    for subject,info in fleet.info.items():
        local=np.arange(info['period'])+.5
        states=fleet.at((local-info['offset'])%info['period'])[subject]
        extents=[]
        for t,state in zip(local,states,strict=True):
            q=animation(subject,info,t)
            pts=posed_hull(subject,q['gear'],q['shaft_deg'])@axes(*state[3:])+state[:3]
            extents.append(pts)
        n=len(extents)
        m=len(lenses)
        radial=np.empty((n,m))
        span=np.empty((n,m))
        for off in range(0,n,24):
            group=extents[off:off+24]
            cuts=np.cumsum([0]+list(map(len,group)))[:-1]
            pts=np.vstack(group)
            ix=slice(off,off+len(group))
            for i,lens in enumerate(lenses):
                xyz=(pts-lens.eye)@lens.R.T
                d=np.hypot(xyz[:,1],xyz[:,2])
                theta=np.degrees(np.arctan2(d,xyz[:,0]))
                radial[ix,i]=np.maximum.reduceat(theta,cuts)
                uv=xyz[:,1:]*(theta/np.maximum(d,1e-12))[:,None]
                span[ix,i]=(np.maximum.reduceat(uv,cuts)-np.minimum.reduceat(uv,cuts)).max(1)
                if off==0:
                    pixels,inside=lens.project(group[0])
                    assert abs(span[0,i]*1024/180-np.ptp(pixels,axis=0).max())<1e-7
                    assert (radial[0,i]<=90)==inside.all()
        per={}
        for key,views in specs.items():
            index,f=zip(*views)
            visible=radial[:,index]<=np.array(f)[None,:]*.5
            spans=np.where(visible,span[:,index]*1024/np.array(f)[None,:],0)
            second=np.sort(spans,axis=1)[:,-2]
            per[key]=second
        results[subject]=per
        print(subject,len(local),'samples',flush=True)
    return results

def describe(data):
    return dict(samples=len(data),both=int((data>0).sum()),six=int((data>=6).sum()),
        twelve=int((data>=12).sum()),twentyfour=int((data>=24).sum()),
        percentiles=np.percentile(data,[5,50,95]).tolist())
def save(results):
    out.mkdir(exist_ok=True,parents=True)
    specs,_=setup()
    report={}
    with (out/'Projected.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['aircraft','local_time_s',*specs])
        for name,per in results.items():
            for j,r in enumerate(zip(*per.values(),strict=True)):w.writerow([name,j+.5,*np.round(r,4)])
    for key in specs:
        d=[v[key] for v in results.values()]
        report[key]=dict(all=describe(np.concatenate(d)),by_aircraft={k:describe(v[key]) for k,v in results.items()})
    save_json(out/'Projected.json',report)
    p=Plate(1680,474+len(specs)*59)
    p.head('Aircraft size across five complete circuits','Second largest full projection at 1 Hz, with the original 1.5 m mast. Every second counts equally, including taxi. Larger aircraft have longer circuits.')
    x=[32,196,417,711,995,1134,1286,1430,1550]
    for label,col in zip(['Layout','Two views','≥6 pixels','≥12 pixels','≥24 pixels','C172P','DA42','DA62','A320','737'],[32,196,417,711,988,1123,1242,1353,1465,1575]):
        p.word(col,154,label,18,pale,True)
    p.word(1123,120,'Projected span of 6 px or more in two views',16,teal)
    for j,(key,items) in enumerate(report.items()):
        y=211+59*j
        d=items['all'];n=d['samples']
        if key in ['135','approach']:p.d.rectangle((18,y-10,1657,y+39),'#1a3346')
        p.word(32,y,key+'°' if key.isdigit() else key.capitalize(),20,ink,True)
        p.word(196,y,f"{d['both']/n:.1%}",19,ink)
        for col,tag in ((417,'six'),(711,'twelve')):
            p.bar(col,y+8,164,d[tag]/n,teal)
            p.word(col+182,y,f"{d[tag]/n:.1%}",18,teal,True)
        p.word(988,y,f"{d['twentyfour']/n:.1%}",18,pale)
        for col,q in zip([1123,1242,1353,1465,1575],items['by_aircraft'].values()):p.word(col,y,f"{q['six']/q['samples']:.1%}",17,ink)
    assert n==3720
    for j,line in enumerate([
        'Each sample projects the articulated aircraft hull into all six lenses. The span is the longer dimension of its axis-aligned image bounds.',
        'A clipped hull counts as unavailable. Each percentage uses all 3,720 seconds or one complete aircraft circuit. The pixel thresholds are descriptive only.',
        'These are geometric opportunities before buildings, trees, haze, blur, noise, classifier or association losses. They do not predict detection probability.',
        'Uniform rings use +25° pitch. The four named layouts reuse the two fixed runway positions. See the measured clip results for actual two-track support.']):
        p.word(32,242+len(specs)*59+j*47,line,18)
    p.im.save(out/'Projected.png')
if __name__=='__main__':save(measure())
