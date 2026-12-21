"""End-to-end lab monitor check. No window is opened in this run.

Runs its own time-bounded demo, loads the raw HTTP camera, and changes all
six lenses only after the demo it started reports readiness. Retains the
unannotated calibration records and the derived display as distinct data.
"""
import numpy as np,os,sys,subprocess,queue,threading,time,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from sitegeo import ROOT,save_json,read_json
import scope
from scope import draw,reader,axes,change,out,WIDTH,HEIGHT
from session_guard import claim
import cv2

duration=29
schedule=[(0,135,25),(6,160,25),(12,190,12),(23,135,25)]

def record(job):
    messages=queue.Queue(maxsize=1)
    done=threading.Event()
    worker=threading.Thread(target=reader,args=(done,messages),daemon=True)
    worker.start()
    temp=out/f'Clip_{job.pid}.mp4'
    encoder=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pixel_format','rgb24',
          '-video_size',f'{WIDTH}x{HEIGHT}','-framerate','12','-i','pipe:0','-c:v','libx264','-threads','3',
          '-preset','veryfast','-crf','16','-vf','scale=out_color_matrix=bt709:out_range=tv',
          '-pix_fmt','yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
          '-movflags','+faststart',str(temp)],stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    frames=[];next_tick=0;transitions=[];idx=0;pending=None;prev=None;layouts={}
    pool=ThreadPoolExecutor(max_workers=1)
    start=time.monotonic()
    try:
        while job.poll() is None and time.monotonic()-start<duration+20:
            try:h,pix=messages.get(timeout=.4)
            except queue.Empty:continue
            v=h['vision'];cal=h['calibration']
            if not cal['settled']:continue
            if not frames:first=v['captured']
            delta=v['captured']-first
            day=round(delta*12)
            if day<next_tick:continue
            if day>next_tick+26:raise TimeoutError('more than two seconds between frames')
            if pending and pending.done():
                transitions.append(pending.result())
                pending=None
            if idx+1<len(schedule) and pending is None and delta>=schedule[idx+1][0]:
                idx+=1
                pending=pool.submit(change,schedule[idx][1:],.12)
            stamp=int(cal.get('layout_stamp',0))
            assert cal['rejected']==0 and 0<=stamp<len(schedule)
            _,angle,pitch=schedule[stamp]
            for c in cal['cameras'].values():
                assert abs(c['fov']-angle)<.001 and abs(axes(c)[1]-pitch)<.001
            key=str(stamp)
            layouts.setdefault(key,cal)
            assert layouts[key]['cameras']==cal['cameras']
            assert v['compact_mount']
            # Time is a presentation choice, never used as an estimator input.
            elapsed=v['time_s']
            cam=0 if 473<=elapsed<476 else 1 if 485<=elapsed<490 else 2 if 490<=elapsed<493 else -1
            a=time.perf_counter()
            page=draw(h,pix,cam,True,'RECORDED')
            b=time.perf_counter()
            frame=page.tobytes()
            if prev is not None:
                for _ in range(next_tick,day):encoder.stdin.write(prev)
            encoder.stdin.write(frame)
            if not any(q['stamp']==stamp for q in frames if q['phase']=='monitoring') and v['phase']=='monitoring':
                page.save(out/f'Layout{stamp}.png')
            prev=frame
            frames.append(dict(index=day,duplicates_before=day-next_tick,camera=cam,
                t=elapsed,serial=v['serial'],frame=v['frame'],epoch=v['epoch'],stamp=stamp,
                phase=v['phase'],degrees=angle,latency_ms=v['latency_ms'],draw_ms=1000*(b-a),
                age_after_draw_ms=1000*(b-v['captured']),alerts=v['alerts'],
                observed={name:q['angle_deg'] for name,q in v['tracks'].items() if q['state']=='measured'}))
            next_tick=day+1
    finally:
        done.set()
        worker.join(timeout=4)
        pool.shutdown(wait=True)
        encoder.stdin.close()
        encoder.wait(timeout=25)
    if pending:transitions.append(pending.result())
    assert encoder.returncode==0 and frames
    assert len(transitions)==3 and len(layouts)==4
    assert all(sum(q['stamp']==i and q['phase']=='monitoring' for q in frames)>5 for i in range(4))
    assert all(a['serial']<b['serial'] and a['t']<b['t'] for a,b in zip(frames,frames[1:]))
    report=dict(transitions=transitions,layouts=layouts,frames=frames,video_frames=next_tick,
        presented=len(frames),duplicates=next_tick-len(frames),
        draw_ms=np.percentile([f['draw_ms'] for f in frames],[50,95]).tolist(),
        age_ms=np.percentile([f['age_after_draw_ms'] for f in frames],[50,95]).tolist())
    save_json(out/'Control.json',report)
    temp.replace(out/'Control.mp4')
    print('Displayed',len(frames),'slots',next_tick,'transitions',transitions,flush=True)

def test():
    cv2.setNumThreads(2)
    out.mkdir(exist_ok=True)
    with claim():pass
    cmd=[sys.executable,'-u',str(ROOT/'lab.py'),'--demo','--seconds',str(duration),'--start','470',
         '--edge','1024','--cube','1024','--grid','2','--hz','12','--scenic','--airline','--low-latency',
         '--paired-motion','--paced','--layered','--multi-cube','--ring-radius','.12',
         '--fisheye-fov','135','--fisheye-pitch','25']
    path=out/'Console.txt'
    with path.open('wb') as f:
        job=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            before=time.monotonic()
            while b'Local lab running at ' not in path.read_bytes():
                if job.poll() is not None or time.monotonic()-before>105:raise RuntimeError('test lab failed to start')
                time.sleep(.1)
            record(job)
        finally:job.wait(timeout=duration+130)
    assert job.returncode==0
    for ext in ('log','json'):shutil.copyfile(ROOT/f'Results/Streams/lab.{ext}',out/f'Lab.{ext}')
if __name__=='__main__':test()
