"""Bounded Unreal response verification. All sensors observe the same paused instant."""
from range_run import launch_capture,save_crop,plan
from optical_calibration import preset
from types import SimpleNamespace
from sitegeo import ROOT,save_json,read_json,np
from study_images import lens_image
import hashlib,json,time,bridge,zlib

out=ROOT/'Results/LensResponse'
zero=(0.,)*4
mild=(.42,.85,1.1,.38)
strong=(.8,1.6,2.,1.4)
tests={'reference':[zero]*6,
       'single':[mild]+[zero]*5,
       'isolated':[(0,0,1.5,0),(.7,.7,0,0),(0,0,0,1.75),(.15,1.25,0,0),(0,0,0,-1.5),(0,0,4,0)],
       'combined':[mild]*6,'stress':[strong]*6,'restored':[zero]*6}
specs=[('equidistant',135,.5,.5,0),('equisolid',160,.5,.5,0),('stereographic',190,.5,.5,0),
       ('equidistant',65,.5,.5,0),('equisolid',48,.46,.54,.86),('equidistant',220,.52,.5,0)]
def settings(values,t):return dict(zip(bridge.response_keys,(t,*values)))
def drive(sub,model,folder,noise):
    f=sub.read(55)
    hub=bridge.hub
    assert f.meta['settled'] and not f.meta['accepted']
    now=plan()[23]['start_s']+19/12
    for i,(projection,fov,cx,cy,focal) in enumerate(specs):
        key=f'cam{i}'
        hub.push('camera',key,dict(t=1,forward=0,right=0,up=0,heading=0,pitch=6,roll=0))
        hub.push('calibration',key,preset(projection,fov,1,14,cx,cy,focal))
    hub.push('replay','fleet',dict(t=1,seconds=now,rate=0))
    frames={};latencies=[];count=13;rejected=0;previous=[zero]*6
    for stamp,(label,values) in enumerate(tests.items(),1):
        if label=='isolated':
            # Direct UDP bypasses validation in the local sender only. The game
            # independently rejects stale, extra, missing and out-of-range values.
            base=dict(settings(strong,25),kind='response',id='cam0')
            for bad in [dict(t=2),dict(sigma_rim_px=1.61),dict(fringe_px=3),dict(falloff_ev=True),
                        dict(t=-1),dict(extra=1),dict(sigma_center_px='0')]:
                hub.sock.sendto(json.dumps(dict(base,**bad)).encode(),('127.0.0.1',49008));rejected+=1
            del base['fringe_px']
            hub.sock.sendto(json.dumps(base).encode(),('127.0.0.1',49008));rejected+=1
        for i,(before,after) in enumerate(zip(previous,values)):
            if before!=after:
                hub.push('response',f'cam{i}',settings(after,stamp))
                count+=1
        deadline=time.monotonic()+6
        hits=0
        while hits<5:
            f=sub.read(3);m=f.meta
            if time.monotonic()>deadline:raise TimeoutError((label,m['accepted'],count,m['rejected'],rejected))
            if m['accepted']<count or m['rejected']<rejected:continue
            assert m['accepted']==count and m['rejected']==rejected and abs(m['time_s']-now)<1e-6
            assert m['settled'] and not m['layered'] and 'aircraft' not in m
            assert m['grid']==2 and m['edge']==1024
            hits+=1
        latencies.append(1000*(time.perf_counter()-f.captured))
        for i,response in enumerate(values):
            cam=m['cameras'][f'cam{i}']
            assert cam['direct']==(i in (3,4)) and cam['fov']==specs[i][1] and not cam['electrons']
            assert np.allclose([cam.get(k,0) for k in bridge.response_keys[1:]],response)
        frames[label]=dict(meta=m,crc=zlib.crc32(f.bgr),serial=f.serial)
        save_crop(folder/(label+'.png'),f.bgr)
        previous=values
        print(label,count,rejected,m['time_s'],flush=True)
    return dict(frames=frames,latency_ms=latencies,stats=sub.stats())
if __name__=='__main__':
    folder=out/'Bench'
    folder.mkdir(exist_ok=True,parents=True)
    hashes={q:hashlib.sha256((ROOT/q).read_bytes()).hexdigest() for q in [
        'Sim/Shaders/Fisheye.usf','Sim/Source/OpticsImaging/Private/ProjectLens.cpp',
        'Sim/Source/KDABOptics/OpticsFeed.cpp','response_capture.py','bridge.py']}
    launch_capture(folder,SimpleNamespace(edge=1024,cube=1536,electrons=0,label='direct'),hashes,drive,25)
