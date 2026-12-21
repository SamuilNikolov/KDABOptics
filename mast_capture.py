"""Stepped, no-noise camera placement trials on the matched physical schedule."""
from cache_trial import inputs,design as physical,read_json,save_json,ROOT,out as reference
from profile_run import (np,bridge,pct,GuardedMotion,lens_from_record,ThreadPoolExecutor,save_crop,
                         time,zlib,sys,SimpleNamespace,shutil,launch_capture)
from mast_layout import layout,verify
import hashlib

out=ROOT/'Results/Mast'
# Full field on the uniform ring or the two fixed approach eyes. Heights relative to roof.
cases={'raised':(135,6,.007),'raised_less_fog':(135,6,.0005),'lower_less_fog':(135,1.5,.0005),
       'pair':(30,1.5,.007),'pair_raised':(30,6,.007),'pair_less_fog':(30,6,.0005),
       'pair_lower_clear':(30,1.5,.0005),'sector':(46,6,.007),'sector_low':(46,1.5,.007),
       'middle':(135,4.5,.007),'pair_middle':(30,4.5,.007)}
def plan(key):
    angle,height,density=cases[key]
    base=physical('135')
    params=dict(field=angle,height_m=height,layout=layout(angle,height,1),windows=base['windows'],
        response=base['response'],fog_density=density)
    if density!=.007:
        params['weather']=dict(t=1,sun_azimuth=43,sun_elevation=39,sun_lux=65000,sky_factor=1.25,fog_density=density)
    return params

def validate(cal,p):
    assert (cal['edge'],cal['cube'],cal['grid'],cal['step_hz'])==(1024,1536,2,12)
    assert not cal['shutter_ms'] and cal['layered']
    verify(cal,p['layout'])
    for k,c in cal['cameras'].items():
        assert not c['electrons'] and c['direct']==(c['fov']<=80) and c['cached_detail']==c['direct']
        np.testing.assert_allclose([c[s] for s in bridge.response_keys[1:]],p['response'],rtol=1.e-6)
    ref=read_json(reference/'135/00.json')['calibration']['weather']
    expected=p.get('weather',ref)
    for k,v in expected.items():assert abs(cal['weather'][k]-v)<1e-7

def collect(sub,model,folder,noise):
    assert not noise
    p=read_json(folder/'plan.json')
    first=sub.read(55).meta
    assert first['settled'] and first['accepted']==first['rejected']==0
    send=bridge.hub.push
    send('layout','rig',p['layout'])
    for i in range(6):send('response',f'cam{i}',dict(zip(bridge.response_keys,[1,*p['response']])))
    if 'weather' in p:send('weather','site',p['weather'])
    count=7+int('weather' in p)
    until=time.monotonic()+25
    while time.monotonic()<until:
        m=sub.read(12).meta
        assert not m['rejected']
        if m['accepted']==count and m['settled'] and m['loaded_percent']>=99.99:break
    else:raise TimeoutError('awaiting settled layout')
    cal={k:m[k] for k in ('edge','cube','grid','shutter_ms','cameras','weather','layered','step_hz')}
    assert m['layout_stamp']==1
    validate(cal,p)
    lenses=[lens_from_record(cal,i) for i in range(6)]
    stamp=0
    measured=[]
    ages=[]
    with ThreadPoolExecutor(max_workers=1) as pool:
        saved=None
        for idx,item in enumerate(p['windows']):
            clock=item['start_s']+np.arange(30)/12
            for attempt in range(1,6):
                stamp+=1
                send('replay','fleet',dict(t=stamp,seconds=item['start_s'],rate=1))
                tracker=GuardedMotion(model,lenses,compact=True)
                until=time.monotonic()+24
                rows=[]
                while len(rows)<30:
                    if time.monotonic()>until:raise TimeoutError('missing optical frames')
                    f=sub.read(6)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert m['settled'] and m['loaded_percent']>=99.99 and m['accepted']==count+stamp
                    assert not m['rejected'] and 'poses' not in m and 'aircraft' not in m
                    assert cal=={k:m[k] for k in cal}
                    if abs(m['time_s']-clock[len(rows)])>1.e-6:break
                    if rows and (m['frame']!=rows[-1]['frame']+1 or f.serial!=rows[-1]['serial']+1):break
                    a=time.perf_counter()
                    objects=tracker.step(f.bgr)
                    b=time.perf_counter()
                    d=tracker.propose.detector
                    rows.append(dict(t=m['time_s'],frame=m['frame'],serial=f.serial,objects=objects,filtered=d.filtered,
                        withheld=d.overload,latency_ms=(b-f.captured)*1000,inference_ms=(b-a)*1000))
                    if len(rows)==20:
                        photo=f.bgr
                        rows[-1]['crc']=zlib.crc32(photo)
                if len(rows)==30:break
            if len(rows)!=30:raise ValueError(('discontinuous frames',idx,len(rows)))
            if saved:saved.result(timeout=5)
            saved=pool.submit(save_crop,folder/f'{idx:02d}.png',photo)
            save_json(folder/f'{idx:02d}.json',dict(plan=item,calibration=cal,rows=rows))
            measured.append(dict(index=idx,**item,attempts=attempt,frame=rows[0]['frame']))
            ages.extend(q['latency_ms'] for q in rows[7:])
            print(folder.name,idx,item['subject'],item['phase'],attempt,flush=True)
        saved.result(timeout=5)
    return dict(windows=measured,latency_ms=pct(ages),stats=sub.stats())

def launch(key,driver=collect,folder=None):
    p=plan(key)
    sha=inputs()
    assert sha==read_json(reference/'135/plan.json')['sha256']
    for f in ['mast_capture.py','mast_layout.py','runway_pair.py','ring_control.py']:
        sha[f]=hashlib.sha256((ROOT/f).read_bytes()).hexdigest()
    if folder is None:folder=out/key
    if (folder/'run.json').exists():raise ValueError('complete')
    if shutil.disk_usage(ROOT).free<9e9:raise OSError('disk reserve')
    folder.mkdir(exist_ok=True,parents=True)
    save_json(folder/'plan.json',dict(**p,sha256=sha))
    # Direct plates are enabled only for pairs. Each 190-degree sensor still has a separate cube.
    args=SimpleNamespace(label='mount',edge=1024,step_hz=12,cube=1536,electrons=0,scenic=True,
        airline=True,parked=True,layered=True,multi=True,planar=p['field']<=80,fps_cap=16)
    launch_capture(folder,args,sha,driver,260)
if __name__=='__main__':launch(sys.argv[1])
