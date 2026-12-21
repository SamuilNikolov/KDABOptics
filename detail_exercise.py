"""Incremental control validation for two narrow lens caches, on loopback only."""
from sitegeo import np,read_json,save_json
from study_images import lens_image
from optics import lens_from_record
from range_run import save_crop
from guarded_motion import GuardedMotion
from proposals import Classifier
import bridge,time,runway_pair,cv2

def exercise(sub,folder):
    f=sub.read(55)
    runway_pair.configure(runway_pair.approach)
    accepted=12
    def receive():
        t=time.monotonic()
        while True:
            f=sub.read(4)
            if time.monotonic()-t>12:raise TimeoutError('cached calibration')
            m=f.meta
            assert not m['rejected'] and 'aircraft' not in m
            if m['accepted']==accepted and m['settled']:return f
    def post(kind,key,**kwargs):
        nonlocal accepted
        bridge.hub.push(kind,key,kwargs)
        accepted+=1
    initial=receive()
    assert runway_pair.ready(initial.meta,True,runway_pair.approach)
    initial0=lens_image(initial.bgr,0)
    initial5=lens_image(initial.bgr,5)
    record=[]
    def stats(name):
        f=receive()
        for _ in range(3):f=receive()
        a,b=[lens_image(f.bgr,j) for j in (0,5)]
        x,y=(cv2.absdiff(u,v) for u,v in ((initial0,a),(initial5,b)))
        row=dict(name=name,m0=float(x.mean()),m5=float(y.mean()),hi=int(x.max()),n=int((x.max(2)>5).sum()),
             slots=[k for k,v in f.meta['cameras'].items() if v.get('cached_detail')])
        print(row,flush=True)
        record.append(row)
        save_json(folder/'control.json',record)
        save_crop(folder/(name+'.png'),np.hstack([a,b]))
        return f
    stats('original')
    for i,fov in enumerate([46,190,30]):
        post('lens','cam0',t=i+1,fov=fov,ev=14)
        f=stats(['zoom','wide','return'][i])
        assert f.meta['cameras']['cam0']['fov']==fov
        assert f.meta['cameras']['cam0']['cached_detail']==(fov<=80)
    az,pitch,_=runway_pair.approach[0]
    rel=az-read_json('Data/rig.json')['heading_deg']
    for i,(right,yaw) in enumerate([(0,6),(2,0),(0,0)]):
        post('camera','cam0',t=10+10*i,forward=0,right=right,up=0,heading=rel+yaw,pitch=pitch,roll=0)
        f=stats(['yaw','offset','home'][i])
        delta=np.linalg.norm(np.subtract(f.meta['cameras']['cam0']['enu'],initial.meta['cameras']['cam0']['enu']))
        assert abs(delta-right)<1e-4
    for i,key in enumerate(['haze','reference']):
        preset=read_json('Data/daylight.json')[key]
        post('weather','site',**dict(preset,t=10+i))
        f=stats(key)
        assert abs(f.meta['weather']['fog_density']-preset['fog_density'])<1e-5
    tr=GuardedMotion(Classifier(),[lens_from_record(f.meta,i) for i in range(6)])
    post('replay','fleet',t=51,seconds=947.2,rate=1.)
    times=[]
    frames=[]
    while len(frames)<60:
        f=receive()
        now=time.perf_counter()
        hits=tr.step(f.bgr)
        end=time.perf_counter()
        times.append([f.captured,(end-now)*1000,(end-f.captured)*1000])
        frames.append(dict(t=f.meta['time_s'],frame=f.meta['frame'],serial=f.serial,skip=f.skipped,objects=hits))
    array=np.array(times)
    stats=dict(hz=59/(array[-1,0]-array[0,0]),analysis_ms=np.percentile(array[:,1],[50,95]).tolist(),
               latency_ms=np.percentile(array[:,2],[50,95]).tolist(),skips=sum(a['skip'] for a in frames[1:]))
    save_json(folder/'flight.json',dict(stats=stats,calibration=f.meta,rows=frames))
    print(stats)
    return record

def check(folder):
    rows=read_json(folder/'control.json')
    d={q['name']:q for q in rows}
    assert all(d[k]['m0']>1 for k in ('zoom','wide','yaw','haze'))
    assert d['offset']['n']>200
    assert d['wide']['slots']==['cam5']
    assert all(q['m5']<.15 for q in rows if q['name']!='haze')
    for k in ('return','home','reference'):assert d[k]['m0']<.15
    flight=read_json(folder/'flight.json')
    from range_score import score_clip
    from flight import Fleet
    data=dict(calibration=flight['calibration'],plan=dict(subject='A320neo',phase='live'),rows=flight['rows'][:30])
    m,detail=score_clip(data,Fleet())
    print(m['counts'])
    save_json(folder/'flight_score.json',dict(sample=m,detail=detail))
    assert m['counts']['confirmed']>=10 and not m['counts']['nominal_alerts']

if __name__=='__main__':
    from profile_approach import out
    check(out/'exercise')
