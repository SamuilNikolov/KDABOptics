"""Test coherent 60 Hz loopback input under six-camera full render load.
The straight tracks and gentle mast movement are numerical test signals only.
"""
import time,math,threading,http.client,json,hashlib
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from sitegeo import ROOT,np,read_json,enu,llh
from range_run import launch_capture,save_crop
from verify_stream import pct
import bridge
scene=read_json('Data/scene.json')
rig=read_json('Data/rig.json')
names=[x['id'] for x in scene['aircraft']]
mount=enu(*scene['mount'])
start=np.array([enu(*a['llh']) for a in scene['aircraft']])
start[:,2]+=65
speed=np.array([32,47,52,82,90])
duration=10
rate=60

def trajectory(t):
    # Horizontal turn through north including a 359 -> 0 yaw wrap.
    theta=math.radians(4*t-20)
    factor=speed/math.radians(4)
    offset=np.column_stack(((math.cos(math.radians(20))-math.cos(theta))*factor,
           (math.sin(theta)+math.sin(math.radians(20)))*factor,speed*.03*t))
    return start+offset,mount+[0,0,.1*math.sin(t)],(4*t-20)%360

def sample(t):
    positions,roof,heading=trajectory(t)
    items=[]
    for key,(lon,lat,h) in zip(names,llh(positions),strict=True):
        items.append(dict(kind='truth',id=key,lon=lon,lat=lat,h=h,heading=heading,
                          pitch=2,roll=math.degrees(math.atan(math.radians(4)*speed[len(items)]/9.81))))
    lon,lat,h=llh(roof)
    items.append(dict(kind='rig',id='rig',lon=lon,lat=lat,h=h,heading=rig['heading_deg'],pitch=0,roll=0))
    for camera in rig['cameras']:
        items.append(dict(kind='camera',id=camera['id'],forward=0,right=0,up=0,heading=camera['yaw'],
                          pitch=camera['pitch']+math.sin(t),roll=0))
    return dict(t=t,items=items)

def send(address,start_at):
    c=http.client.HTTPConnection(*address,timeout=2)
    lag=[];service=[]
    try:
        for i in range(duration*rate+1):
            t=i/rate
            payload=json.dumps(sample(t),separators=(',',':'))
            time.sleep(max(0,start_at+t-time.perf_counter()))
            begin=time.perf_counter()
            lag.append(1000*(begin-start_at-t))
            c.request('POST','/v1/poses/scene',payload,{'Content-Type':'application/json'})
            response=c.getresponse()
            body=json.loads(response.read())
            assert response.status==202 and body['t']==t,body
            service.append(1000*(time.perf_counter()-begin))
    finally:c.close()
    return dict(sent=len(lag),submission_late_ms=pct(lag),http_round_trip_ms=pct(service))

def observe(start_at):
    rows=[]
    while time.perf_counter()<start_at+duration+.55:
        state=bridge.hub.observe()
        now=time.perf_counter()-start_at
        stamp=state['poses']
        if not stamp['count']:continue
        assert state['rejected']==0 and stamp['size']==12
        ts=list(stamp['applied_s'].values())
        assert len(ts)==12 and max(ts)==min(ts)
        t=ts[0]
        positions,roof,heading=trajectory(t)
        aircraft=state['aircraft']
        err=np.linalg.norm([positions[i]-aircraft[k]['enu'] for i,k in enumerate(names)],axis=1)
        yaw=max(abs((aircraft[k]['heading_pitch_roll'][0]-heading+180)%360-180) for k in names)
        eyes=state['cameras']
        eye_error=max(np.linalg.norm(roof-c['enu']) for c in eyes.values())
        pitch_error=max(abs(math.degrees(math.asin(eyes[k]['forward'][2]))-
                     rig['cameras'][int(k[-1])]['pitch']-math.sin(t)) for k in eyes)
        rows.append(dict(frame=state['frame'],count=stamp['count'],last=stamp['t'],t=t,elapsed=now,
                         position_m=float(max(err)),heading_deg=yaw,eye_m=eye_error,pitch_deg=pitch_error))
    return rows

def drive(sub,model,folder,noise):
    sub.read(50)
    with bridge.ThreadingHTTPServer(('127.0.0.1',0),bridge.Handler) as server,ThreadPoolExecutor(max_workers=3) as pool:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        start_at=time.perf_counter()+.2
        jobs=pool.submit(send,server.server_address,start_at),pool.submit(observe,start_at)
        lag=[];frames=[];skips=0;exports=[];stamps=[]
        try:
            while time.perf_counter()<start_at+duration+.7:
                frame=sub.read(2)
                assert not {'aircraft','poses'}.intersection(frame.meta)
                if frame.captured<start_at:continue
                if not frames or frames[-1]<5<=frame.captured-start_at:
                    exports.append(pool.submit(save_crop,folder/('Start.png' if not frames else 'North.png'),frame.bgr))
                if 'pose_time_s' in frame.meta:stamps.append(frame.meta['pose_time_s'])
                frames.append(frame.captured-start_at)
                skips+=frame.skipped
                lag.append(1000*(time.perf_counter()-frame.captured))
            sender,rows=[future.result(timeout=3) for future in jobs]
        finally:server.shutdown()
    for export in exports:export.result()
    assert len(stamps)>70 and stamps[-1]==duration and min(np.diff(stamps))>=0
    assert rows[-1]['count']==sender['sent'] and rows[-1]['t']==duration
    mid=[r for r in rows if .5<r['elapsed']<duration]
    delta=np.diff([r['t'] for r in mid])
    assert len(mid)>30 and min(delta)>=0
    errors={k:pct([x[k] for x in rows]) for k in ('position_m','eye_m','heading_deg','pitch_deg')}
    assert errors['position_m']['max']<.01 and errors['eye_m']['max']<.001,errors
    assert errors['heading_deg']['max']<.1 and errors['pitch_deg']['max']<.1,errors
    summary=dict(coherent_camera_frames=len(stamps),sender=sender,observed=rows[-1]['count'],observations=len(rows),errors=errors,
                 repeated=int(np.sum(delta==0)),advance_ms=pct(delta*1e3),
                 observed_age_ms=pct([1e3*(x['elapsed']-x['t']) for x in mid]),
                 camera_hz=(len(frames)-1)/(frames[-1]-frames[0]),frames=len(frames),skips=skips)
    print(summary,flush=True)
    return dict(summary=summary,latency_ms=pct(lag),rows=rows)

if __name__=='__main__':
    folder=ROOT/'Results'/'Sync'
    folder.mkdir(exist_ok=True)
    files=['verify_sync.py','bridge.py','Sim/Source/KDABOptics/OpticsFeed.cpp']
    hashes={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in files}
    launch_capture(folder,SimpleNamespace(edge=1024,cube=1536,label='standard',electrons=0),hashes,drive,20)
