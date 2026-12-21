"""Bounded offscreen test of throughput, frame age and game/render/GPU timing.
Fixed simulation step makes per-pixel comparison across passes possible.
"""
import csv,re,time,os,subprocess,sys,zlib
from sitegeo import ROOT,save_json,read_json,np
from profile_approach import csvpath
from range_run import save_crop,Subscriber,plan,bridge
from fisheye_layout import configure
from guarded_motion import GuardedMotion
from proposals import Classifier
from optics import lens_from_record
from concurrent.futures import ThreadPoolExecutor

out=ROOT/'Results/RingProfile'
# Cube edge, layered scenery, per-pixel sample grid, optional engine flags.
designs={'full':(1536,False,2,[]),'layer':(1536,True,2,[]),
    'single':(1536,True,1,[]),'compact':(1024,True,2,[]),
    'lag':(1536,True,2,['r.OneFrameThreadLag 0'])}
def unit(path):
    with path.open(encoding='utf-8-sig',errors='replace') as file:
        rows=list(csv.reader(file))
    keys=['FrameTime','GameThreadTime','RenderThreadTime','GPUTime','RHIThreadTime','GPUMem/LocalUsedMB']
    cols=[rows[0].index(k) for k in keys]
    steady=[]
    for row in rows[76:]:
        try:steady.append([float(row[k]) for k in cols])
        except (IndexError,ValueError):continue
    assert len(steady)>60
    summary={k:np.percentile(np.array(steady)[:,i],[50,95]).tolist() for i,k in enumerate(keys)}
    return dict(csv=path.name,used=len(steady),summary=summary)

def save_frame(frame,folder):
    save_crop(folder/'Climb.png',frame.bgr)
    save_json(folder/'Climb.json',dict(meta=frame.meta,crc=zlib.crc32(frame.bgr)))

def observe(sub,folder,model):
    first=sub.read(65)
    assert first.meta['settled'] and first.meta['step_hz']==12
    configure(bridge.hub,(135,)*6,25)
    start=plan()[25]['start_s']
    bridge.hub.push('replay','fleet',dict(t=1,seconds=start,rate=1))
    rows=[];saved=None;tracker=None;limit=time.perf_counter()+22
    with ThreadPoolExecutor(max_workers=1) as pool:
        while time.perf_counter()<limit:
            frame=sub.read(4)
            m=frame.meta
            if m['seek_stamp']!=1:continue
            assert m['settled'] and m['accepted']==13 and m['rejected']==0 and m['loaded_percent']>=99.99
            assert 'aircraft' not in m and all(c['fov']==135 for c in m['cameras'].values())
            i=round((m['time_s']-start)*12)
            if tracker is None:tracker=GuardedMotion(model,[lens_from_record(m,j) for j in range(6)])
            t=time.perf_counter()
            observations=tracker.step(frame.bgr)
            finish=time.perf_counter()
            if i==19:saved=pool.submit(save_frame,frame,folder)
            rows.append(dict(n=i,frame=m['frame'],serial=frame.serial,t=m['time_s'],captured=frame.captured,
                   observations=len(observations),readback=(frame.published-frame.captured)*1000,
                   receive=(frame.received-frame.published)*1000,wait=(t-frame.received)*1000,
                   detect=(finish-t)*1000,age=(finish-frame.captured)*1000))
            if i>=179:break
        if saved:saved.result()
    use=[r for r in rows if 32<=r['n']<=178]
    assert len(use)>65 and saved is not None and rows[-1]['n']>=179
    span=use[-1]['captured']-use[0]['captured']
    width=use[-1]['frame']-use[0]['frame']
    summed={k:np.percentile([x[k] for x in use],[50,95]).tolist() for k in ('readback','receive','wait','detect','age')}
    return dict(output_hz=width/span,consumed_hz=(len(use)-1)/span,missed=width+1-len(use),
                elapsed_s=span,stats=sub.stats(),timing=summed,rows=rows)

from session_guard import one_session

@one_session
def run(name):
    cube,layered,grid,extra=designs[name]
    folder=out/name
    folder.mkdir(exist_ok=True,parents=True)
    if (folder/'run.json').exists():raise ValueError('already measured')
    model=Classifier()
    model(np.zeros((2,3,24,24),'f'))
    before=set(csvpath.glob('*.csv'))
    commands=','.join(extra+['CsvProfile Frames=213'])
    cmd=['C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe',
         str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
         '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStream',
         '-OpticsEdge=1024',f'-OpticsCube={cube}','-ReplayRate=0','-OpticsStepHz=12','-ExecCmds='+commands,
         '-OpticsLabSeconds=22',f'-OpticsLabParent={os.getpid()}','-OpticsStreamHz=60',f'-OpticsGrid={grid}']
    if layered:cmd.append('-OpticsLayered')
    path=folder/'run.log'
    with path.open('wb') as log:
        job=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until=time.monotonic()+75
            while ('Optics stream pid=%d '%job.pid).encode() not in path.read_bytes():
                if job.poll() is not None or time.monotonic()>until:raise RuntimeError('stream startup failure')
                time.sleep(.12)
            with Subscriber(job.pid) as sub:results=observe(sub,folder,model)
        finally:job.wait(timeout=135)
    events=path.read_text(errors='replace')
    assert job.returncode==0 and 'Optics bounded lab ending' in events
    m=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',events)
    results['producer']=dict(zip(('published','dropped','pending','requested'),map(int,m.groups())))
    files=set(csvpath.glob('*.csv'))-before
    assert len(files)==1,files
    results.update(name=name,unit=unit(files.pop()),settings=designs[name])
    save_json(folder/'run.json',results)
    print(name,results['output_hz'],results['missed'],results['timing'],results['unit'])
if __name__=='__main__':run(sys.argv[1])
