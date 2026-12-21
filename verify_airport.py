"""Launch one short offscreen lab, switch layouts in flight and check the returned sensor poses."""
from sitegeo import ROOT,save_json,read_json,np
from session_guard import claim
from mast_layout import verify,layout
import airport_layout as optics
from scope import reader,draw,cycle_layout,change
import time,sys,queue,threading,shutil,subprocess
from collections import Counter

duration=38
height=6
folder=ROOT/'Results/Monitor/Airport'
states=['ring','approach','sector','split','opposed','ring','145']
def observe(job):
    frames=queue.Queue(1)
    stop=threading.Event()
    t=threading.Thread(target=reader,args=(stop,frames),daemon=True)
    t.start()
    samples=[]
    commands=[]
    seen=Counter()
    poses={}
    current=1
    first=None
    try:
        while job.poll() is None:
            try:h,rgb=frames.get(timeout=.6)
            except queue.Empty:continue
            v=h['vision']
            c=h['calibration']
            stamp=int(c.get('layout_stamp',-1))
            if not c['settled'] or stamp<=0:continue
            if first is None:first=v['captured']
            elapsed=v['captured']-first
            assert stamp<=current and not c['rejected']
            name=states[stamp-1]
            assert c['frame']==v['frame'] and c['time_s']==v['time_s']
            assert v['compact_mount'] and v['detector']=='adaptive_motion'
            if stamp not in poses:
                if name=='145':verify(c,layout(145,height,stamp))
                else:optics.validate(c,name,height)
                poses[stamp]=c
            for k,row in c['cameras'].items():
                old=poses[stamp]['cameras'][k]
                for field in ('enu','forward','right','up','fov','direct','cached_detail'):
                    assert row[field]==old[field]
            measurements={k:q['angle_deg'] for k,q in v['tracks'].items() if q['state']=='measured'}
            samples.append(dict(stamp=stamp,elapsed_s=elapsed,serial=v['serial'],frame=v['frame'],epoch=v['epoch'],
                phase=v['phase'],measured=measurements,age_ms=v['latency_ms'],clock=v['time_s']))
            if v['phase']=='monitoring':
                seen[stamp]+=1
                if seen[stamp]==14:
                    page=draw(h,rgb,0 if name in ('approach','sector') else -1,True,'LIVE',True,name,0,True)
                    page.save(folder/f'{stamp}_{name}.png')
            if current==stamp and seen[stamp]>=14 and current<len(states) and elapsed>=current*5:
                before=time.monotonic()
                next_name=states[current]
                if next_name=='145':result=change((145,25),.12,height)
                else:result=cycle_layout(c,height)
                current+=1
                commands.append(dict(confirmed=result,delay_ms=(time.monotonic()-before)*1000))
                print(commands[-1],flush=True)
    finally:
        stop.set()
        t.join(timeout=5)
    save_json(folder/'Session.json',dict(poses=poses,transitions=commands,samples=samples,monitoring=seen))
    assert len(poses)==len(states)==len(seen) and min(seen.values())>=14
    assert all(a['serial']<b['serial'] and a['clock']<b['clock'] and a['stamp']<=b['stamp'] for a,b in zip(samples,samples[1:]))
    assert len({q['epoch'] for q in samples if q['phase']=='monitoring'})>=len(states)
    print(len(samples),'display samples, monitoring',dict(seen))

def run():
    with claim():pass
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'Console.txt'
    cmd=[sys.executable,'-u',str(ROOT/'lab.py'),'--rooftop','--demo','--roof-layout','ring','--start','229',
        '--seconds',str(duration),'--mast-height',str(height),'--adaptive-noise','--sensor-noise','8000']
    with path.open('wb') as f:
        game=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until=time.monotonic()+105
            while b'Local lab running at ' not in path.read_bytes():
                if game.poll() is not None or time.monotonic()>until:raise RuntimeError('monitor lab did not load')
                time.sleep(.1)
            observe(game)
        finally:game.wait(timeout=duration+125)
    assert game.returncode==0
    for ext in ('log','json'):shutil.copyfile(ROOT/f'Results/Streams/lab.{ext}',folder/f'Lab.{ext}')
    print(read_json(folder/'Lab.json')['summary'])
if __name__=='__main__':run()
