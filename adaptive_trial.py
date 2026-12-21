"""Repeat a fixed physical capture using the experimental sparse candidate filter.

A second replay is needed because the original time series retains only one
full RGB image from each clip. Require exactly the same clocks, measured poses,
sensor noise keys, and 30 archived images before comparing tracker outputs.
"""
from cache_trial import (design,inputs,out as original,read_json,save_json,shutil,ROOT,validate,
                         launch_capture,SimpleNamespace,hashlib,sys,zlib,image,summarize)
from profile_run import bridge,configure,np,time,pct,lens_from_record
from adaptive_motion import AdaptiveGuard
from buffered_trial import Reader
from field_integrity import clip,Fleet

out=ROOT/'Results/Adaptive'
def collect(source,model,folder,noise):
    p=read_json(folder/'plan.json')
    assert noise==p['electrons']
    first=source.read(55).meta
    assert not first['accepted'] and not first['rejected'] and first['settled']
    configure(bridge.hub,None,p['pitch'],0,t=0,radius=p['radius'])
    for i,profile in enumerate(p['specs']):bridge.hub.push('calibration',f'cam{i}',profile)
    if noise:
        for i in range(6):bridge.hub.push('noise',f'cam{i}',dict(t=1,electrons=noise,read_e=3,seed=101+i))
    for i in range(6):bridge.hub.push('response',f'cam{i}',dict(zip(bridge.response_keys,[1,*p['response']])))
    sent=24 if noise else 18
    measured=[]
    ages=[]
    stamp=0
    with Reader(source) as sub:
        for j,item in enumerate(p['windows']):
            ref=original/folder.name
            prior=read_json(ref/f'{j:02d}.json')
            old=prior['rows']
            cal=prior['calibration']
            validate(cal,p)
            lenses=[lens_from_record(cal,i) for i in range(6)]
            for attempt in range(1,6):
                stamp+=1
                tracker=AdaptiveGuard(model,lenses,compact=True)
                bridge.hub.push('replay','fleet',dict(t=stamp,seconds=item['start_s'],rate=1))
                rows=[]
                end=time.monotonic()+23
                while len(rows)<30:
                    if time.monotonic()>end:raise TimeoutError('missing frame')
                    f=sub.read(5)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert not m['rejected'] and m['accepted']==sent+stamp and m['settled'] and m['loaded_percent']>=99.99
                    assert not ('poses' in m or 'aircraft' in m)
                    r=old[len(rows)]
                    if m['time_s']!=r['t']:break
                    if noise:
                        seeds=[m['cameras'][f'cam{i}'].pop('noise_key') for i in range(6)]
                        assert r['noise_keys']==seeds
                    assert cal=={k:m[k] for k in cal}
                    a=time.perf_counter()
                    objects=tracker.step(f.bgr)
                    b=time.perf_counter()
                    d=tracker.propose.detector
                    entry=dict(t=m['time_s'],frame=m['frame'],serial=f.serial,objects=objects,
                        filtered=d.filtered,withheld=d.overload,latency_ms=(b-f.captured)*1000,inference_ms=(b-a)*1000)
                    if noise:entry['noise_keys']=seeds
                    if len(rows)==19:
                        crc=zlib.crc32(f.bgr)
                        if crc!=r['crc']:raise ValueError(('different reference',folder.name,j,crc,r['crc']))
                        entry['crc']=crc
                    rows.append(entry)
                if len(rows)==30:break
            assert len(rows)==30
            for k in ('frame','serial'):assert np.all(np.diff([v[k] for v in rows])==1)
            save_json(folder/f'{j:02d}.json',dict(plan=item,calibration=cal,rows=rows))
            measured.append(dict(index=j,**item,attempts=attempt,frame=rows[0]['frame']))
            ages.extend(q['latency_ms'] for q in rows[7:])
            print(folder.name,j,item['subject'],item['phase'],attempt,flush=True)
        return dict(windows=measured,latency_ms=pct(ages),stats=sub.stats())

def run(key):
    p=design(key)
    prior=original/key
    sha=inputs()
    assert dict(**p,sha256=sha)==read_json(prior/'plan.json')
    folder=out/key
    if (folder/'run.json').exists():raise ValueError('already complete')
    if shutil.disk_usage(ROOT).free<8e9:raise OSError('disk reserve')
    folder.mkdir(exist_ok=True,parents=True)
    for file in ['adaptive_trial.py','adaptive_motion.py','buffered_trial.py']:
        sha[file]=hashlib.sha256((ROOT/file).read_bytes()).hexdigest()
    for j in range(30):
        src=prior/f'{j:02d}.png'
        dst=folder/src.name
        if not dst.exists():shutil.copyfile(src,dst)
    save_json(folder/'plan.json',dict(**p,sha256=sha))
    args=SimpleNamespace(label='mount',step_hz=12,edge=1024,**p)
    launch_capture(folder,args,sha,collect,300)

def check(key):
    folder=out/key
    p=read_json(folder/'plan.json')
    run=read_json(folder/'run.json')
    assert run['sha256']==p['sha256'] and len(run['windows'])==30
    ms=[]
    for j,w in enumerate(p['windows']):
        r=read_json(folder/f'{j:02d}.json')
        old=read_json(original/key/f'{j:02d}.json')
        assert w==old['plan']==r['plan'] and r['calibration']==old['calibration']
        assert len(r['rows'])==30
        for a,b in zip(r['rows'],old['rows'],strict=True):
            assert a['t']==b['t'] and a.get('noise_keys')==b.get('noise_keys')
        assert zlib.crc32(image(folder/f'{j:02d}.png')[0])==r['rows'][19]['crc']==old['rows'][19]['crc']
        ms.extend(v['inference_ms'] for v in r['rows'][7:])
    s=summarize(key,folder,run,ms)
    fleet=Fleet()
    rows=[clip(folder,j,fleet) for j in range(30)]
    assert s['support']==[r['supported'] for r in rows]
    save_json(folder/'directional.json',dict(clips=rows,**s,directional=np.array([q['directions'] for q in rows]).sum(0).tolist()))
if __name__=='__main__':
    if sys.argv[1]=='verify':check(sys.argv[2])
    elif sys.argv[1]=='run':run(sys.argv[2])
    else:raise ValueError('require run or verify')
