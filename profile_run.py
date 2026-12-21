"""Second event schedule for the optical projection and mixed-field checks.
Only guarded image motion on these clips. Freeze photos and tracks before scoring.
"""
from range_run import ROOT,read_json,save_json,weights,np,bridge,plan as original_plan,save_crop,launch_capture,pct
from optical_calibration import preset,profiles,coefficients
from fisheye_layout import configure
from guarded_motion import GuardedMotion
from optics import lens_from_record,axes
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import hashlib,shutil,time,zlib,sys

out=ROOT/'Results/FieldTransfer'
standard=(160,)*6
designs={key:(key,standard,12) for key in profiles}
designs.update(wide=('equidistant',(190,)*6,12),tilted=('equidistant',(135,)*6,25),
               mixed=('equidistant',(120,190)*3,12),reverse=('equidistant',(190,120)*3,12))
def windows():
    schedule=[]
    for key,q in read_json('Data/circuits.json')['tracks'].items():
        e=q['events']
        times={'roll':e['rotation']-5,'climb':e['liftoff']+20,'downwind':.5*(e['downwind']+e['base']),
            'final':(e['final']+e['flare'])*.5,'rollout':e['touchdown']+9,'taxi':e['exit']+33}
        for label,t in times.items():
            start=(t-q['offset']-1.35)%q['period']
            for old in original_plan():
                if old['subject']==key:
                    delta=abs(old['start_s']-start)
                    assert min(delta,q['period']-delta)>3
            schedule.append(dict(subject=key,phase=label,start_s=start))
    return schedule

def frozen():
    files=['Data/circuits.json','Data/rig.json','profile_run.py','optical_calibration.py','detect.py',
           'proposals.py','corroborate.py','guarded_motion.py','range_run.py','fisheye_layout.py','bridge.py',
           'Sim/Source/KDABOptics/OpticsDisplay.cpp','Sim/Source/KDABOptics/LensCalibration.cpp',
           'Sim/Source/KDABOptics/CircuitReplay.cpp','Sim/Shaders/Fisheye.usf',
           'Results/tile_check.json','Results/part_import.json']
    return {q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in [weights,*[ROOT/x for x in files]]}

def settings(name):
    law,fields,pitch=designs[name]
    return dict(law=law,fields=list(fields),pitch=pitch,windows=windows(),specs=[preset(law,f,1) for f in fields])
def validate(meta,design):
    assert (meta['edge'],meta['cube'],meta['grid'],meta['step_hz'])==(1024,design.get('cube',1536),2,12)
    assert not meta['shutter_ms'] and meta['layered']==design.get('layered',False)
    rig=read_json('Data/rig.json')
    heading=rig['heading_deg']
    if 'radius' in design:
        from optics import Lens
        origin=Lens(rig,rig['cameras'][0]).eye
    for i,d in enumerate(design['specs']):
        c=meta['cameras'][f'cam{i}']
        if 'response' in design:
            np.testing.assert_allclose([c[k] for k in bridge.response_keys[1:]],design['response'],rtol=1.e-6)
        assert c['fov']==d['fov'] and c['ev']==14 and c['cx']==c['cy']==511.5
        assert not c['focal_override_px'] and c['direct']==design.get('planar',False) and c['electrons']==design.get('electrons',0)
        if c['electrons']:assert c['read_e']==3
        if 'radius' in design:
            assert c['cached_detail']==(design['planar'] and design['layered'])
            offset=axes(heading+60*i)[0]*design['radius']
            np.testing.assert_allclose(c['enu'],origin+offset,rtol=0,atol=.0001)
        np.testing.assert_allclose(c['k'],coefficients(d),atol=1.e-9)
        assert abs(axes(heading+60*i,design['pitch'])-np.array([c['forward'],c['right'],c['up']])).max()<1.e-6

def collect(sub,model,folder,noise):
    design=read_json(folder/'plan.json')
    initial=sub.read(50).meta
    assert initial['settled'] and initial['accepted']==initial['rejected']==0
    configure(bridge.hub,None,design['pitch'],0,t=0,radius=design.get('radius',0))
    for i,profile in enumerate(design['specs']):bridge.hub.push('calibration',f'cam{i}',profile)
    initial_commands=12
    if noise:
        assert design['electrons']==noise and design['match_noise']
        for i in range(6):bridge.hub.push('noise',f'cam{i}',dict(t=1,electrons=noise,read_e=3,seed=101+i))
        initial_commands+=6
    if 'response' in design:
        for i in range(6):
            bridge.hub.push('response',f'cam{i}',dict(zip(bridge.response_keys,[1,*design['response']])))
        initial_commands+=6
    stamp=0
    measured=[]
    elapsed=[]
    cal=None
    with ThreadPoolExecutor(max_workers=1) as pool:
        saved=None
        for idx,item in enumerate(design['windows']):
            expected=item['start_s']+np.arange(30)/12
            for retry in range(5):
                stamp+=1
                bridge.hub.push('replay','fleet',dict(t=stamp,seconds=item['start_s'],rate=1))
                rows=[];start=time.monotonic()
                while len(rows)<30:
                    limit=26 if design.get('radius') and not design.get('planar') else 9
                    if time.monotonic()-start>limit:raise TimeoutError('missing camera frame')
                    f=sub.read(3)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert not m['rejected'] and m['accepted']==initial_commands+stamp
                    assert not ('aircraft' in m or 'poses' in m) and m['settled'] and m['loaded_percent']>=99.99
                    if abs(m['time_s']-expected[len(rows)])>1.e-6:break
                    if noise:
                        keys=[]
                        for i in range(6):
                            c=m['cameras'][f'cam{i}']
                            key=c.pop('noise_key')
                            assert key==(101+i+int(m['time_s']*100000+.5))%2**32
                            keys.append(key)
                    if cal is None:
                        cal={k:m[k] for k in ('edge','cube','grid','shutter_ms','cameras','weather','layered','step_hz')}
                        validate(cal,design)
                        lenses=[lens_from_record(cal,i) for i in range(6)]
                    assert cal=={k:m[k] for k in cal}
                    if not rows:tracker=GuardedMotion(model,lenses,compact=design.get('radius',0)>0)
                    a=time.perf_counter()
                    objects=tracker.step(f.bgr)
                    b=time.perf_counter()
                    detector=tracker.propose.detector
                    rows.append(dict(t=m['time_s'],frame=m['frame'],serial=f.serial,objects=objects,
                                filtered=detector.filtered,withheld=detector.overload,
                                latency_ms=(b-f.captured)*1e3,inference_ms=(b-a)*1e3))
                    if len(rows)==20:
                        photo=f.bgr
                        rows[-1]['crc']=zlib.crc32(photo)
                    if noise:rows[-1]['noise_keys']=keys
                if len(rows)==30:break
            assert len(rows)==30,(idx,retry,len(rows))
            if saved:saved.result(timeout=4)
            saved=pool.submit(save_crop,folder/f'{idx:02d}.png',photo)
            save_json(folder/f'{idx:02d}.json',dict(plan=item,calibration=cal,rows=rows))
            measured.append(dict(index=idx,**item,attempts=retry+1,frame=rows[0]['frame']))
            elapsed.extend(q['latency_ms'] for q in rows[7:])
            print(folder.name,idx,item['subject'],item['phase'],retry,flush=True)
        saved.result(timeout=4)
    return dict(windows=measured,latency_ms=pct(elapsed),stats=sub.stats())

def run(name):
    design=settings(name)
    path=out/name
    if (path/'run.json').exists():raise ValueError('existing trial')
    if shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('disk reserve')
    path.mkdir(exist_ok=True,parents=True)
    design['sha256']=frozen()
    if name!='equidistant':
        assert design['sha256']==read_json(out/'equidistant/plan.json')['sha256']
    save_json(path/'plan.json',design)
    args=SimpleNamespace(label='transfer',edge=1024,cube=1536,step_hz=12,electrons=0)
    launch_capture(path,args,design['sha256'],collect,92)
if __name__=='__main__':run(sys.argv[1])
