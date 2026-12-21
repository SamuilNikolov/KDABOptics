"""Repeated, stepped replay using the same physical six-camera layout as the live lab."""
import sys,shutil,zlib,hashlib,re
from mount_run import (design as original,read_json,save_json,ROOT,out as source,hashes,collect,
                       SimpleNamespace,validate,launch_capture)
from profile_run import np,preset
from profile_score import summarize,image
from response_capture import zero

out=ROOT/'Results/Physical'
# Field, tilt, source edge, full-well, scene optics
experiments={str(f):(f,25,1536,0,'moderate') for f in (105,120,125,130,135,140,145,150,160,170,180,190,210)}
experiments['wide']=(190,12,1536,0,'moderate')
experiments['low']=(135,12,1536,0,'moderate')
for n in (768,1024,1280):
    experiments['source'+str(n)]=(135,25,n,0,'moderate')
for f in (120,135,145,160,190):
    experiments['clean'+str(f)]=(f,25,1536,0,'clear')
    for n in (1150,8000,65000):
        experiments[f'noise{n}_{f}']=(f,25,1536,n,'moderate')

def design(name):
    f,p,n,e,opt=experiments[name]
    config=original('offset')
    config.update(layered=True,multi=True,cube=n,fields=[f]*6,pitch=p,
        specs=[preset('equidistant',f,1) for _ in range(6)],electrons=e,match_noise=e>0,fps_cap=16)
    if opt=='clear':config['response']=list(zero)
    return config

def inputs():
    s=hashes()
    for key in ['cache_trial.py','Sim/Source/KDABOptics/LayoutTransaction.cpp',
            'Sim/Source/KDABOptics/Exposure.cpp','session_guard.py','Sim/Source/OpticsImaging/Private/OpticalStream.cpp']:
        s[key]=hashlib.sha256((ROOT/key).read_bytes()).hexdigest()
    return s

def run(name):
    cfg=design(name)
    folder=out/name
    if (folder/'run.json').exists():raise ValueError('capture already complete')
    if shutil.disk_usage(ROOT).free<9e9:raise OSError('low disk')
    sha=inputs()
    if name!='135':assert sha==read_json(out/'135/plan.json')['sha256']
    folder.mkdir(parents=True,exist_ok=True)
    save_json(folder/'plan.json',dict(**cfg,sha256=sha))
    params=SimpleNamespace(label='mount',edge=1024,step_hz=12,**cfg)
    launch_capture(folder,params,sha,collect,265)

def verify(name):
    folder=out/name
    cfg=design(name)
    plan=read_json(folder/'plan.json')
    run=read_json(folder/'run.json')
    assert plan==dict(**cfg,sha256=run['sha256'])
    assert run['sha256']==read_json(out/'135/plan.json')['sha256']
    assert len(run['windows'])==30
    events=(folder/'run.log').read_text(errors='replace')
    for tag in ['Optics enhanced scenery parked=42','Optics B739 airline paint active',
            'Optics separate cube plates enabled','Scenic.json done','Optics trial finished by local recorder']:
        assert tag in events,tag
    m=re.search(r'Optics cube renders background=(\d+) fleet=(\d+)',events)
    still,flying=map(int,m.groups())
    assert 6<=still<100 and flying>=6*900,(still,flying)
    reference=None
    ms=[];overload=[];hashes=[];equal=[];diff=[]
    comparison='offset190' if name=='wide' else 'offset'
    for j,w in enumerate(cfg['windows']):
        q=read_json(folder/f'{j:02d}.json')
        before=read_json(source/comparison/f'{j:02d}.json')
        assert q['plan']==w==before['plan']
        r=q['rows']
        assert len(r)==30
        assert [a['t'] for a in r]==[a['t'] for a in before['rows']]
        for field in ('frame','serial'): assert np.all(np.diff([a[field] for a in r])==1)
        if reference is None:
            reference=q['calibration']
            validate(reference,cfg)
        assert q['calibration']==reference
        if cfg['electrons']:
            for a in r:
                noise=[(101+i+int(a['t']*100000+.5))%2**32 for i in range(6)]
                assert noise==a['noise_keys']
        ms.extend(a['inference_ms'] for a in r[7:])
        overload.append(sum(len(a['withheld']) for a in r))
        photo=image(folder/f'{j:02d}.png')[0]
        assert photo.shape==(2048,3072,3) and zlib.crc32(photo)==r[19]['crc']
        hashes.append(r[19]['crc'])
        if name in ('wide','135'):
            old=image(source/comparison/f'{j:02d}.png')[0]
            assert zlib.crc32(old)==before['rows'][19]['crc']
            difference=np.abs(photo.astype('i2')-old)
            diff.append([float(difference.mean()),int(difference.max()),float((difference>3).mean())])
            equal.append(sum(a['objects']==b['objects'] for a,b in zip(before['rows'],r,strict=True)))
    save_json(folder/'verification.json',dict(count=900,crc=hashes,background_draws=still,fleet_draws=flying,
              exact_detection_lists=equal,withheld=overload,absolute_channel_change=diff))
    return summarize(name,folder,run,ms)

if __name__=='__main__':
    action,*names=sys.argv[1:]
    if action=='run' and len(names)==1:run(names[0])
    elif action=='verify':
        for name in names:verify(name)
    else:raise ValueError('run NAME or verify NAME ...')
