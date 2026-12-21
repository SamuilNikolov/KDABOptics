"""A bounded multi-phase live camera trial. No reports or truth in inference.
Writes image observations first. Evaluate from a different process after exit.
"""
import argparse,os,time,subprocess,hashlib,zlib,re
import traceback
from concurrent.futures import ThreadPoolExecutor
from sitegeo import ROOT,read_json,save_json,np
from stream import Subscriber
from proposals import ImageTracker,Classifier,weights
import cv2,bridge
from verify_stream import pct

out=ROOT/'Results'/'Coverage'
phases=['rotation','climb','outbound','bank','approach','taxi']
def plan():
    tracks=read_json('Data/circuits.json')['tracks']
    result=[]
    for key,info in tracks.items():
        ev=info['events']
        # Chosen from circuit events, before inspection of detector outputs.
        for name,local in zip(phases,[
            ev['rotation']+1,ev['liftoff']+9,ev['crosswind']-5,
            .5*(ev['crosswind']+ev['downwind']),ev['flare']-8,ev['exit']+16],strict=True):
            t=(local-info['offset'])%info['period']
            result.append(dict(subject=key,phase=name,start_s=(t-1.35)%info['period']))
    return result

def save_crop(path,pixels):
    encoded=cv2.imencode('.png',pixels,[cv2.IMWRITE_PNG_COMPRESSION,2])[1]
    encoded.tofile(path)

def drive(sub,model,folder,noise):
    # Binary calibration comes only from the read-only stream. The test plan
    # controls the scene clock, never the location of a search region.
    f=sub.read(50)
    assert 'aircraft' not in f.meta and f.meta['settled']
    if folder.name in ('pair','direct'):
        import runway_pair
        runway_pair.configure()
        end=time.perf_counter()+3
        while not runway_pair.ready(f.meta,folder.name=='direct'):
            if time.perf_counter()>end:raise TimeoutError('runway pair not settled')
            f=sub.read(2)
    if noise:
        for i in range(6):bridge.hub.push('noise',f'cam{i}',dict(t=1,electrons=noise,read_e=3,seed=101+i))
    times=[];windows=[]
    with ThreadPoolExecutor(max_workers=1) as worker:
        pending=None
        for idx,item in enumerate(plan()):
            bridge.hub.push('replay','fleet',dict(t=idx+1,seconds=item['start_s'],rate=1))
            tracker=ImageTracker(model,adaptive=True)
            rows=[]
            begin=time.perf_counter()
            while len(rows)<30:
                if time.perf_counter()-begin>6:raise TimeoutError('insufficient frames')
                f=sub.read(2)
                m=f.meta
                assert 'aircraft' not in m and m['loaded_percent']>=99.99
                if m['seek_stamp']!=idx+1:continue
                assert all(c['electrons']==noise for c in m['cameras'].values())
                if not rows:
                    cams=m['cameras']
                    calibration=dict(cameras=cams,edge=m['edge'],weather=m['weather'],layered=m['layered'],
                         cube=m['cube'],grid=m['grid'],shutter_ms=m['shutter_ms'])
                    assert m['time_s']<item['start_s']+.3
                else:
                    assert m['time_s']>rows[-1]['t'] and m['settled']
                    assert all(all(cam[k]==v for k,v in cams[name].items() if k!='noise_key') for name,cam in m['cameras'].items())
                before=time.perf_counter()
                hits=tracker.step(f.bgr)
                end=time.perf_counter()
                detector=tracker.propose.detector
                rows.append(dict(frame=m['frame'],t=m['time_s'],skip=f.skipped,serial=f.serial,objects=hits,
                   latency_ms=(end-f.captured)*1000,inference_ms=(end-before)*1000,
                   filtered=detector.filtered,withheld=detector.overload))
                if len(rows)==20:
                    if pending:pending.result(timeout=3.)
                    rows[-1]['crc']=zlib.crc32(f.bgr)
                    pending=worker.submit(save_crop,folder/f'{idx:02d}.png',f.bgr)
            window=dict(plan=item,calibration=calibration,rows=rows)
            save_json(folder/f'{idx:02d}.json',window)
            windows.append(dict(index=idx,**item,skips=sum(x['skip'] for x in rows[1:]),
                       hz=29/(rows[-1]['t']-rows[0]['t']),max_dt=max(np.diff([x['t'] for x in rows]))))
            times.extend(x['latency_ms'] for x in rows[7:])
            print(idx,item['subject'],item['phase'],round(windows[-1]['hz'],1),flush=True)
        pending.result(timeout=3.)
    return dict(windows=windows,latency_ms=pct(times),stats=sub.stats())

def run(args):
    folder=out/args.label
    folder.mkdir(exist_ok=True,parents=True)
    if (folder/'run.json').exists():raise ValueError('completed coverage run already exists')
    if not (folder/'plan.json').exists() and len(list(out.glob('*/plan.json')))>=4:raise ValueError('coverage limit')
    import shutil
    if shutil.disk_usage(ROOT).free<6_000_000_000:raise ValueError('insufficient capacity')
    hashes={q.name:hashlib.sha256(q.read_bytes()).hexdigest() for q in [weights,ROOT/'proposals.py',ROOT/'detect.py',ROOT/'Data/circuits.json',ROOT/'range_run.py']}
    if args.label in ('direct','pair'):
        hashes['runway_pair.py']=hashlib.sha256((ROOT/'runway_pair.py').read_bytes()).hexdigest()
    save_json(folder/'plan.json',dict(plan=plan(),settings=vars(args),sha256=hashes))
    launch_capture(folder,args,hashes,drive,122 if args.edge>1024 else 102)

from session_guard import one_session,TrialCompletion

@one_session
def launch_capture(folder,args,hashes,driver,seconds):
    limit=480 if args.label=='mount' else 180
    if not 20<=seconds<=limit:raise ValueError('duration outside local evaluation limits')
    model=Classifier()
    model(np.zeros((2,3,24,24),'f'))
    path=folder/'run.log'
    cmd=['C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe',
         str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
         '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStream',
         f'-OpticsEdge={args.edge}',f'-OpticsCube={args.cube}','-ReplayRate=0',
         f'-OpticsLabSeconds={seconds}',f'-OpticsLabParent={os.getpid()}','-OpticsStreamHz=12','-OpticsGrid=2']
    if args.label=='direct':cmd.append('-OpticsDetail')
    if getattr(args,'scenic',False):
        cmd.append('-OpticsScenic')
        if not args.parked:cmd.append('-OpticsNoParking')
    if getattr(args,'airline',False):cmd.append('-OpticsAirline')
    if getattr(args,'planar',False):cmd.append('-OpticsPlanar')
    if getattr(args,'layered',False):cmd.append('-OpticsLayered')
    if getattr(args,'multi',False):cmd.append('-OpticsMultiCube')
    if getattr(args,'fps_cap',0):
        cap=args.fps_cap
        if not 10<=cap<=60:raise ValueError('unsupported wall clock cap')
        cmd.append(f'-ExecCmds=t.MaxFPS {cap}')
    trial=TrialCompletion()
    if getattr(args,'match_noise',False):
        if not args.step_hz:raise ValueError('matched noise needs a stepped replay')
        cmd.append('-OpticsMatchNoise')
    cmd.append(trial.option)
    if getattr(args,'step_hz',0):
        assert 1<=args.step_hz<=90
        cmd.append(f'-OpticsStepHz={args.step_hz}')
    with path.open('wb') as log:
        job=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until=time.monotonic()+65
            while ('Optics stream pid=%d '%job.pid).encode() not in path.read_bytes():
                if job.poll() is not None or time.monotonic()>until:raise RuntimeError('stream startup failure')
                time.sleep(.1)
            with Subscriber(job.pid) as sub:result=driver(sub,model,folder,args.electrons)
        except Exception:
            traceback.print_exc()
            raise
        finally:
            trial.finish(job,timeout=seconds+105)
    events=path.read_text(errors='replace')
    assert job.returncode==0 and 'Optics bounded lab ending' in events
    m=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',events)
    result['producer']=dict(zip(('published','dropped','pending','requested'),map(int,m.groups())))
    result['sha256']=hashes
    save_json(folder/'run.json',result)
    print(result['latency_ms'],result['producer'])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--label',choices=['standard','pair','detail','direct'],default='standard')
    p.add_argument('--electrons',type=int,choices=[0,8000,1150],default=0)
    p.add_argument('--edge',type=int,choices=[1024,1280,1536],default=1024)
    p.add_argument('--cube',type=int,choices=[1536,2048],default=1536)
    run(p.parse_args())
