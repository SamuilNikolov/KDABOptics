"""Prepare a short fixed-crop review from the stored 720p and 1080p decisions."""
import argparse
from contextlib import contextmanager
import json
import subprocess
from time import sleep

import cv2
import numpy as np

from .material_trials import setup,verify
from .paced_report import load_run
from .recordings import Recording
from .review import INK,MINT,PALE,GOLD,text
from .weather_data import ROOT

# Camera coordinates are fixed for the entire shot. Never use a reference box to move the crop.
# (actor, phase, paint, schedule, first frame, count, left, top) in the 1280 x 720 view.
SHOTS = (
    ('DA42','departure','blue','steady',114,120,780,348),
    ('DA62','landing','blue','steady',184,120,550,328),
    ('DA62','landing','stock','burst',110,150,654,322),
)
W,H = 1296,900
RED = (121,139,255)
DIM = (179,166,148)
BAR = (48,37,25)


def matched(runs):
    a,b = [p for p,_ in runs]
    if (a['edge'],b['edge'])!=(1280,1920):
        raise ValueError('expected 720p followed by Full HD')
    if any(a.get(k,False)!=b.get(k,False) for k in
           ('hashes','backend','threads','bridge_gaps','retry_gap','sustain')):
        raise ValueError('inconsistent model or policy')
    for actor,phase,coat,pattern,first,count,x,y in SHOTS:
        key = actor,phase,coat,pattern
        if not (0<=x<=1280-432 and 0<=y<=720-96 and x%2==y%2==0):
            raise ValueError('unaligned crop')
        for _,trials in runs:
            if key not in trials or not 0<=first<first+count<=len(trials[key]):
                raise ValueError('incomplete shot')


@contextmanager
def capture(path,first=0):
    cap = cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        if not cap.isOpened() or (first and not cap.set(cv2.CAP_PROP_POS_FRAMES,first)):
            raise IOError('cannot seek recording')
        yield cap
    finally:
        cap.release()


def sample(cap,i):
    if cap.get(cv2.CAP_PROP_POS_FRAMES)!=i:
        raise ValueError('decoder and replay differ')
    ok,image = cap.read()
    if not ok:
        raise IOError('unexpected video end')
    return image


def crop(image,edge,x,y):
    scale = edge/1280
    height = edge*9//16
    if edge not in (1280,1920) or image.shape!=(height+(34 if edge==1280 else 42),edge,3):
        raise ValueError('unexpected stored frame shape')
    u,v,w,h = [int(n*scale) for n in (x,y,432,96)]
    view = image[v:v+h,u:u+w]
    if view.shape!=(h,w,3):
        raise ValueError('incomplete sensor crop')
    return (cv2.resize(view,(W,288),interpolation=cv2.INTER_LINEAR),
            cv2.resize(image[height:],(W,34),interpolation=cv2.INTER_AREA))


def decision(row):
    if row['decision']=='dropped':
        return ('Skipped' if row['status']=='stale' else 'No frame'),DIM
    if row['decision']=='missed':
        return 'No detection',GOLD
    if row['decision']=='abstained':
        return 'Type withheld',GOLD
    if row['decision']=='wrong':
        return row['prediction']+'   /   wrong type',RED
    if row['decision']=='correct':
        return row['prediction'],MINT
    raise ValueError('unknown recorded outcome')


def page(shot,offset,images,rows):
    actor,phase,coat,pattern,first,count,x,y = SHOTS[shot]
    if (len(images)!=2 or len(rows)!=2 or rows[0]['scene_s']!=rows[1]['scene_s']
            or any(r['frame']!=first+offset for r in rows)):
        raise ValueError('unpaired exposures')
    canvas = np.full((H,W,3),INK,np.uint8)
    text(canvas,'KDAB    /    MICAPLEX      +      SIMULATED HEAVY RAIN',(22,27),.5,MINT)
    text(canvas,'Reference   '+actor+'   /   '+phase+'   /   '+coat+' paint',(22,67),.86,PALE,2)
    text(canvas,'0%d    /    03'%(shot+1),(1155,28),.58,PALE,1)
    text(canvas,'400 ms outages' if pattern=='burst' else 'Steady input',(985,65),.76,PALE,2)
    for i,(image,row,edge) in enumerate(zip(images,rows,(1280,1920))):
        y0 = 88+i*378
        canvas[y0:y0+56] = BAR
        text(canvas,('1280 x 720','1920 x 1080')[i],(22,y0+36),.74,PALE,2)
        title,color = decision(row)
        text(canvas,'Visual estimate',(300,y0+35),.59,DIM)
        text(canvas,title,(480,y0+37),.81,color,2)
        if row['status']=='processed':
            age = '%.1f ms'%row['age_ms']
            if row['late']:
                age += '   late'
            text(canvas,'Replay age',(945,y0+35),.57,DIM)
            text(canvas,age,(1080,y0+36),.65,GOLD if row['late'] else PALE,2)
        view,credits = crop(image,edge,x,y)
        if row['status']=='processed':
            canvas[y0+56:y0+344] = view
        else:
            text(canvas,'Camera sample skipped',(480,y0+206),.75,DIM,2)
        canvas[y0+344:y0+378] = credits
    text(canvas,'Matched field of view    /    fixed crops enlarged 3x and 2x',(22,878),.61,PALE)
    text(canvas,'30 Hz     /     frame  %03d'%(first+offset),(1005,878),.6,PALE)
    canvas[-5:,:round(W*(offset+1)/count)] = MINT
    return canvas


def frames(runs,preview=False):
    for shot,(actor,phase,coat,pattern,first,count,_,_) in enumerate(SHOTS):
        key = actor,phase,coat,pattern
        records = [Recording(verify(setup(actor,phase,coat,1,True,edge))) for edge in (1280,1920)]
        indices = [count//2] if preview else range(count)
        start = first+indices[0]
        with capture(records[0].path/'Live.mp4',start) as low,capture(records[1].path/'Live.mp4',start) as high:
            for offset in indices:
                i = first+offset
                rows = [trials[key][i] for _,trials in runs]
                if any(r['scene_s']!=rec.scene[i] for r,rec in zip(rows,records)):
                    raise ValueError('camera replay mismatch')
                yield shot,offset,page(shot,offset,[sample(low,i),sample(high,i)],rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--low',default='Paced720811')
    p.add_argument('--high',default='PacedHD811')
    p.add_argument('--preview',action='store_true')
    p.add_argument('--max-fps',type=int,default=0,help='limit encoding workload without changing playback speed')
    a = p.parse_args()
    if a.max_fps<0:
        p.error('invalid encoding rate limit')
    if not all(s.isidentifier() for s in (a.name,a.low,a.high)):
        p.error('use local result names')
    cv2.setNumThreads(1)
    ref = {}
    runs = [load_run(ROOT/name,ref) for name in (a.low,a.high)]
    matched(runs)
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    (folder/'shots.json').write_text(json.dumps(dict(settings=vars(a),shots=SHOTS),indent=2),encoding='utf8')
    if a.preview:
        for shot,offset,image in frames(runs,True):
            cv2.imencode('.png',image)[1].tofile(folder/f'shot{shot+1}.png')
        return
    dest = folder/'KDAB_resolution.mp4'
    cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-threads','1',
           '-f','rawvideo','-pix_fmt','bgr24',
           '-s',f'{W}x{H}','-r','30','-i','-','-an','-c:v','libx264','-threads','1','-crf','16',
           '-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(dest)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as job:
        for shot,offset,image in frames(runs):
            job.stdin.write(image.tobytes())
            if a.max_fps:
                sleep(1/a.max_fps)
        job.stdin.close()
        if job.wait():
            raise RuntimeError('video encoder failed')
    with capture(dest) as cap:
        if (cap.get(cv2.CAP_PROP_FRAME_COUNT)!=sum(s[5] for s in SHOTS)
                or cap.get(cv2.CAP_PROP_FPS)!=30):
            raise ValueError('invalid encoded duration')
        for i in (0,60,180,274,315,389):
            if not cap.set(cv2.CAP_PROP_POS_FRAMES,i):
                raise IOError('cannot seek review shot')
            frame = sample(cap,i)
            if frame.shape!=(H,W,3):
                raise ValueError('invalid output size')
            cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,95])[1].tofile(folder/f'frame{i}.jpg')


if __name__=='__main__':
    main()
