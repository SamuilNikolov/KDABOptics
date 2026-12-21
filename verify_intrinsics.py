"""Check realized camera models and validation under changing UDP lens updates."""
from range_run import launch_capture,save_crop
from sitegeo import ROOT,save_json,read_json,np
from optical_calibration import preset,profiles,coefficients
from types import SimpleNamespace
import bridge,time,json,zlib,hashlib,shutil
from optics import lens_from_record
out=ROOT/'Results/Intrinsics'
def drive(sub,model,folder,noise):
    first=sub.read(60)
    assert first.meta['settled'] and first.meta['accepted']==first.meta['rejected']==0
    records=[]
    accepted=0
    rejected=0
    def change(tag,updates,bad=()):
        nonlocal accepted,rejected
        for cam,d in updates.items():
            bridge.hub.push('calibration',cam,d)
            accepted+=1
        for d in bad:
            bridge.hub.sock.sendto(json.dumps(d).encode(),('127.0.0.1',49008))
            rejected+=1
        start=time.perf_counter()
        while time.perf_counter()-start<4:
            snap=sub.read(2)
            meta=snap.meta
            if meta['accepted']<accepted or meta['rejected']<rejected:continue
            assert (meta['accepted'],meta['rejected'])==(accepted,rejected)
            assert abs(meta['time_s']-950.9)<1.e-6
            for cam,d in updates.items():
                q=meta['cameras'][cam]
                assert q['fov']==d['fov'] and q['ev']==d['ev']
                np.testing.assert_allclose(q['k'],coefficients(d),atol=1.e-9)
                np.testing.assert_allclose([q['cx'],q['cy'],q['focal_override_px']],
                    [1024*d['cx_norm']-.5,1024*d['cy_norm']-.5,1024*d['focal_norm']],atol=.0001)
            record=dict(tag=tag,ms=(time.perf_counter()-start)*1000,meta=meta,crc=zlib.crc32(snap.bgr))
            save_crop(folder/(tag+'.png'),snap.bgr)
            records.append(record)
            return record
        raise TimeoutError(tag)
    bridge.hub.push('replay','fleet',dict(t=1,seconds=950.9,rate=0))
    accepted+=1
    default=change('default',{})
    for t,name in enumerate(profiles,1):
        change(name,{f'cam{i}':preset(name,160,t) for i in range(6)})
    p=preset('equisolid',150,5,cx=.47,cy=.54,focal=.32)
    set1=change('custom',{'cam0':p})
    msg=dict(p,kind='calibration',id='cam0',t=6)
    set2=change('invalid',{},[dict(msg,k1=-1),dict(msg,cy_norm=-.1),dict(msg,t=5),
        dict(msg,focal_norm=.01),dict(msg,ev=True),dict(msg,k5=0),
        dict(msg,k4=None),{k:v for k,v in msg.items() if k!='k3'},
        dict(kind='lens',id='cam1',fov=230,t=6,ev=11)])
    assert set2['meta']['cameras']==set1['meta']['cameras']
    final=change('restored',{f'cam{i}':preset('equidistant',190,6) for i in range(6)})
    assert final['meta']['cameras']==default['meta']['cameras']
    return dict(samples=records,latency_ms=[q['ms'] for q in records],stats=sub.stats())

if __name__=='__main__':
    assert shutil.disk_usage(ROOT).free>6_000_000_000
    out.mkdir(exist_ok=True,parents=True)
    args=SimpleNamespace(label='intrinsics',edge=1024,cube=1536,electrons=0)
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['optical_calibration.py','Sim/Source/KDABOptics/LensCalibration.cpp','Sim/Shaders/Fisheye.usf','verify_intrinsics.py']}
    launch_capture(out,args,hashes,drive,22)
