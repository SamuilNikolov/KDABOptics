"""Bounded opt-in game-mode test of the actual render, transfer and perception path."""
from pathlib import Path
import time,re,subprocess,argparse,sys,json,os
import numpy as np
import cv2
from stream import Subscriber
from proposals import Classifier,ImageTracker
from sitegeo import ROOT,save_json
import bridge

def pct(a):
    return dict(zip(('p50','p95','max'),np.percentile(a,[50,95,100]).tolist()))

def tag(value):
    if not re.fullmatch('[a-zA-Z0-9_-]{1,32}',value):
        raise argparse.ArgumentTypeError('use 1 to 32 letters, digits, underscores or hyphens')
    return value

from session_guard import one_session

@one_session
def launch(edge,hz,layered,callback,truth=False,prefix='stream',label=None,cube=None,grid=1):
    cube=cube or edge
    if not 256<=cube<=(1536 if layered else 2048) or grid not in range(1,5):raise ValueError('invalid sampling')
    suffix=('layered' if layered else 'full')+f'_{edge}_{hz}'
    if cube!=edge or grid!=1:suffix+=f'_cube{cube}_g{grid}'
    if label is not None:suffix+='_'+tag(label)
    out=ROOT/'Results/Streams'
    out.mkdir(exist_ok=True)
    stem=out/f'{prefix}_{suffix}'
    log=stem.with_suffix('.log')
    exe='C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
    cmd=[exe,str(ROOT/'Sim/KDABOptics.uproject'),'-game','-RenderOffscreen','-nosound','-unattended','-NoSplash',
        '-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540','-OpticsStreamTest',
        '-ReplayRate=0','-ReplayStart=11.04',f'-OpticsEdge={edge}',f'-OpticsCube={cube}',f'-OpticsGrid={grid}',f'-OpticsStreamHz={hz}']
    if layered:cmd.append('-OpticsLayered')
    if truth:cmd.append('-OpticsStreamTruth')
    with log.open('wb') as f:
        start=time.monotonic()
        job=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
        try:
            until=time.monotonic()+90
            while True:
                contents=log.read_bytes()
                if ('Optics stream pid=%d '%job.pid).encode() in contents and b'Optics listening 127.0.0.1:49008' in contents:break
                if job.poll() is not None or time.monotonic()>until:raise RuntimeError('stream unavailable, see '+log.name)
                time.sleep(.08)
            with Subscriber(job.pid,latest=False) as sub:
                result=callback(sub,log,stem,edge,hz,layered)
        finally:
            # The opt-in harness exits itself. Never close a user's own editor.
            job.wait(timeout=100)
    text=log.read_text(errors='replace')
    assert job.returncode==0 and 'Optics stream QA end' in text,log
    m=re.search(r'Optics stream sent=(\d+) dropped=(\d+) pending=(\d+) requested=(\d+)',text)
    assert m,log
    counts=dict(zip(('published','gpu_drops','pending_at_close','requested'),map(int,m.groups())))
    assert sum(list(counts.values())[:3])==counts['requested'] and counts['pending_at_close']<=3
    result['producer']=counts
    assert result['oracle']['grid']==grid and result['oracle']['cube']==cube
    try:other=Subscriber(job.pid)
    except FileNotFoundError:pass
    else:
        other.close()
        raise AssertionError('mapping leaked after shutdown')
    save_json(stem.with_suffix('.json'),result)
    print('elapsed',time.monotonic()-start,counts)
    return result

def oracle(sub,log,edge):
    held={}
    start=time.perf_counter()
    while time.perf_counter()-start<30:
        f=sub.read(20.)
        assert f.meta['time_s']==11.04 and f.meta['settled'] and f.meta['edge']==edge
        held[f.meta['frame']]=f
        if len(held)>4:held.pop(next(iter(held)))
        event=re.search(rb'Optics stream oracle frame=(\d+)',log.read_bytes())
        if not event:continue
        target=int(event[1])
        if f.meta['frame']<target:continue
        assert target in held,(target,list(held))
        paired=held[target]
        ref=cv2.imdecode(np.fromfile(ROOT/'Sim/Saved/Optics/StreamReference.png',np.uint8),cv2.IMREAD_COLOR)
        assert paired.bgr.shape==ref.shape==(edge*2,edge*3,3) and np.std(ref)>24
        diff=cv2.absdiff(ref,paired.bgr)
        stats=dict(frame=target,cube=paired.meta['cube'],grid=paired.meta['grid'],
                   mae=float(diff.mean()),max=int(diff.max()),over_one=int((diff>1).sum()))
        print('paired PNG',stats,flush=True)
        assert stats['max']<=1 and stats['mae']<.2
        return stats,paired
    raise TimeoutError('no paired PNG')

def exercise(model,sub,log,stem,edge,hz,layered):
    paired,f=oracle(sub,log,edge)
    assert 'aircraft' not in f.meta and f.meta['layered']==layered
    sub.latest=True
    prior=sub.read(1)
    time.sleep(.6)
    after=sub.read(1)
    gap=after.serial-prior.serial-1
    assert gap>=1 and after.skipped==gap and after.meta['time_s']==11.04
    print('slow reader lost',gap,'latest delivered',after.serial,flush=True)
    bridge.hub.push('replay','fleet',dict(t=1,rate=1,seconds=8.25))
    tracker=ImageTracker(model)
    records=[]
    thumbnail=None
    while True:
        f=sub.read(1)
        m=f.meta
        assert 'aircraft' not in m
        if m['seek_stamp']!=1:continue
        assert m['rate']==1 and (not records or m['time_s']>records[-1]['t'])
        begin=time.perf_counter()
        hits=tracker.step(f.bgr)
        done=time.perf_counter()
        records.append(dict(serial=f.serial,frame=m['frame'],t=m['time_s'],clock=f.captured,
            warmup=len(records)<7,objects=hits,skipped=f.skipped,readback_ms=(f.published-f.captured)*1000,
            received_ms=(f.received-f.captured)*1000,inference_ms=(done-begin)*1000,total_ms=(done-f.captured)*1000))
        if m['time_s']>=11.04 and thumbnail is None:
            thumbnail=f.bgr.copy()
            for q in hits:
                cam=q['camera']
                x,y=cam%3*edge,cam//3*edge
                a,b,c,d=q['bbox']
                cv2.rectangle(thumbnail,(x+a-5,y+b-5),(x+c+5,y+d+5),(120,245,115),1)
        if m['time_s']>=13.25:break
    assert len(records)>15
    active=records[7:]
    assert any(row['objects'] for row in active)
    span=active[-1]['clock']-active[0]['clock']
    timing={k:pct([q[k] for q in active]) for k in ('readback_ms','received_ms','inference_ms','total_ms')}
    timing['frame_interval_ms']=pct(np.diff([q['clock'] for q in active])*1000)
    observed=(len(active)-1)/span
    simtime=active[-1]['t']-active[0]['t']
    result=dict(oracle=paired,edge=edge,hz=hz,layered=layered,backpressure_skips=gap,timing=timing,
                sensor_fps=observed,game_fps=(active[-1]['frame']-active[0]['frame'])/span,
                scene_rate=simtime/span,scored_frames=len(active),scored_skips=sum(q['skipped'] for q in active),
                hit_count=sum(len(q['objects']) for q in active),snapshot=sub.stats())
    save_json(stem.with_suffix('.tracks.json'),dict(cameras=f.meta['cameras'],edge=edge,frames=records))
    cv2.imencode('.png',cv2.resize(thumbnail,(1536,1024),interpolation=cv2.INTER_AREA))[1].tofile(stem.with_suffix('.png'))
    print(result,flush=True)
    assert abs(result['scene_rate']-1)<.02
    # A fresh lens setting must be reflected in the paired frames themselves.
    bridge.hub.push('lens','cam3',dict(t=1,ev=21,fov=140))
    deadline=time.perf_counter()+2.
    while time.perf_counter()<deadline:
        moved=sub.read(1.)
        if moved.meta['cameras']['cam3']['fov']==140:
            means=[float(moved.bgr[k//3*edge:k//3*edge+edge,k%3*edge:k%3*edge+edge].mean()) for k in range(6)]
            assert means[3]<min(means[:3])*.4 and moved.meta['cameras']['cam3']['ev']==21
            result['lens_means_after']=means
            return result
    raise TimeoutError('lens command not observed')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--edge',type=int,choices=[512,768,1024,1280,1536],default=768)
    p.add_argument('--hz',type=int,choices=range(8,91),default=20)
    p.add_argument('--layered',action='store_true')
    p.add_argument('--tag',type=tag,help='Keep this trial separate from the baseline')
    p.add_argument('--grid',type=int,choices=[1,2,3,4],default=1)
    p.add_argument('--cube',type=int,choices=[768,1024,1280,1536,2048])
    a=p.parse_args()
    model=Classifier()
    model(np.zeros((2,3,24,24),'f'))
    launch(a.edge,a.hz,a.layered,lambda *args:exercise(model,*args),label=a.tag,grid=a.grid,cube=a.cube)
