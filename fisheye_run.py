"""Fixed-time six-camera FOV experiment. Image observations before scoring."""
from range_run import plan,launch_capture,save_crop,pct,weights
from proposals import ImageTracker
from sitegeo import ROOT,np,read_json,save_json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import hashlib,shutil,time,bridge,zlib,sys

out=ROOT/'Results/Fisheye'
angles=(90,120,150,160,170,180,190,210,220)
def source_hashes():
    files=[weights,*[ROOT/k for k in ('proposals.py','detect.py','range_run.py','fisheye_run.py',
                'Data/circuits.json','Data/rig.json','Results/tile_check.json','Results/part_import.json',
                'Sim/Source/KDABOptics/CircuitReplay.cpp','Sim/Source/KDABOptics/OpticsDisplay.cpp')]]
    return {q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in files}

def drive(sub,model,folder,noise):
    f=sub.read(65)
    assert f.meta['settled'] and f.meta['step_hz']==12 and 'aircraft' not in f.meta
    field=int(folder.name)
    for i in range(6):bridge.hub.push('lens',f'cam{i}',dict(t=1,ev=14.,fov=field))
    windows=[];clock=[];stamp=0
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending=None
        for idx,item in enumerate(plan()):
            expected=item['start_s']+np.arange(30)/12
            for attempt in range(4):
                tracker=ImageTracker(model,adaptive=True)
                stamp+=1
                bridge.hub.push('replay','fleet',dict(t=stamp,seconds=item['start_s'],rate=1))
                rows=[];start=time.perf_counter()
                saved=None
                while len(rows)<30:
                    if time.perf_counter()-start>12:raise TimeoutError('fixed step timed out')
                    f=sub.read(4)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert not m['rejected'] and 'aircraft' not in m and 'poses' not in m
                    assert m['step_hz']==12 and m['loaded_percent']>=99.99 and m['settled']
                    if abs(m['time_s']-expected[len(rows)])>1.e-6:break
                    assert all(c['fov']==field and c['ev']==14 and not c['direct'] and not c['electrons']
                               and c['focal_override_px']==0 for c in m['cameras'].values())
                    if not rows:
                        cal={k:m[k] for k in ('edge','cube','grid','shutter_ms','cameras','weather','layered','step_hz')}
                    else:
                        assert m['cameras']==cal['cameras'] and m['weather']==cal['weather']
                    before=time.perf_counter()
                    hits=tracker.step(f.bgr)
                    end=time.perf_counter()
                    det=tracker.propose.detector
                    rows.append(dict(frame=m['frame'],t=m['time_s'],serial=f.serial,objects=hits,
                         latency_ms=(end-f.captured)*1000,inference_ms=(end-before)*1000,
                         filtered=det.filtered,withheld=det.overload))
                    if len(rows)==20:
                        saved=f.bgr
                        rows[-1]['crc']=zlib.crc32(saved)
                if len(rows)==30:break
                print('retry',idx,attempt,len(rows),flush=True)
            assert len(rows)==30,(field,idx,len(rows),m['time_s'],expected[0])
            if pending:pending.result(timeout=5.)
            pending=worker.submit(save_crop,folder/f'{idx:02d}.png',saved)
            save_json(folder/f'{idx:02d}.json',dict(plan=item,calibration=cal,rows=rows))
            windows.append(dict(index=idx,**item,attempts=attempt+1,t0=rows[0]['t'],frame=rows[0]['frame']))
            clock.extend(q['latency_ms'] for q in rows[7:])
            print(field,idx,item['subject'],item['phase'],m['frame'],flush=True)
        pending.result(timeout=5.)
    return dict(windows=windows,latency_ms=pct(clock),stats=sub.stats())

def run(field,seconds):
    if field not in angles or not 70<=seconds<=180:raise ValueError('invalid trial')
    folder=out/str(field)
    if (folder/'run.json').exists():raise ValueError('completed trial, choose another field')
    if shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('disk reserve')
    folder.mkdir(parents=True,exist_ok=True)
    hashes=source_hashes()
    args=SimpleNamespace(label='fisheye',cube=1536,edge=1024,step_hz=12,electrons=0)
    save_json(folder/'design.json',dict(fov=field,sha256=hashes,settings=vars(args),plan=plan()))
    launch_capture(folder,args,hashes,drive,seconds)
if __name__=='__main__':run(int(sys.argv[1]),int(sys.argv[2]) if len(sys.argv)>2 else 124)
