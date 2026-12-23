"""Paired synthetic B739 replay with the same lateral change and different report draws."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

import cv2
import numpy as np
from PIL import Image,ImageDraw

from . import block_camera as study
from .block_contrast import RULES
from .check_block_camera import METRICS,rows,verify
from .evidence_film import BG,PANEL,LINE,WHITE,GOLD,TEAL,MUTED,BLUE,X,text,corners
from .evidence_pass import project
from .recordings import read,STORE,Recording
from .reserve_protocol import digest,write_once

CLIP = 'WX_ReserveSquall_departure_B739'
METHOD = 'robust45'
LIMIT = RULES[METHOD][2]
ARMS = (('A',0,GOLD),('B',4,BLUE))
START,STOP,END = 60,480,720


def paired(root):
    source = root/'Cadence836'
    clip = study.verified_clip(source,CLIP)
    rec = Recording(STORE/'WX_ReserveSquall_departure/00_B739_departure')
    if rec.fps!=30 or rec.windows[0]!=(0,0,1280,720) or not np.allclose(
            rec.lenses[0].eye,clip['eye'],rtol=0,atol=.001):
        raise ValueError('camera changed')
    frames = clip['optical']
    clock = {}
    for i,t in enumerate(rec.scene):
        clock.setdefault(float(t),i)  # The analyzer discards repeated scene times.
    indices = [clock[f['t']] for f in frames]
    if indices[0]!=0 or indices[-1]<STOP-1 or any(b<=a for a,b in zip(indices,indices[1:])):
        raise ValueError('unmatched capture times')
    fleet = study.Fleet()
    plan,jobs = study.design(source)
    archive = root/'Block891'
    if plan!=read(archive/'plan.json'):
        raise ValueError('changed inputs')
    tracks = {}
    for name,seed,_ in ARMS:
        spec = dict(clip=CLIP,seed=seed,profile='quick')
        receipt = read(archive/'jobs'/f'{jobs.index(spec):05}.json')
        if receipt['key']['spec']!=spec:
            raise ValueError('unexpected run')
        state = study.measurements(fleet,clip,spec)
        feed,delta = study.prior.reports(state,'side25',1)
        records = list(study.observe(frames,feed))
        audit = study.audit(clip,state,'side25',delta,records)
        control = receipt['rows']['noisy']['methods'][METHOD]
        if audit!=receipt['rows']['side25'] or control['early'] or control['first']:
            raise ValueError('changed causal decision or noisy control')
        history = []
        for p,row,r in records:
            frame = indices[p.frame]
            if rec.scene[frame]!=p.available:
                raise ValueError('exposure mismatch')
            o = p.observation
            if o and clip['targets'][p.frame][frames[p.frame]['observations'].index(o)]!='B739':
                raise ValueError('different displayed track')
            b = r.get('block')
            response = r.get('methods',{}).get(METHOD)
            history.append(dict(frame=frame,time=p.available-frames[0]['t'],stamp=p.stamp-frames[0]['t'],
                track=o['track'] if o else None,xy=project(rec,p.point),
                score=b['score'][METHOD] if b else None,response=response))
        tracks[name] = history
        first = audit['methods'][METHOD]['first']
        if (audit['methods'][METHOD]['early'] or audit['methods']['angle60']['first']
                or (name=='A' and (not first or first['quality']!='verified'
                    or first['source']!='contrast' or not first['aligned'] or first['error']>5))
                or (name=='B' and first) or history[-1]['frame']>=STOP):
            raise ValueError('example no longer matches')
    return rec,dict(zip(indices,frames)),tracks


def graph(d,tracks,t):
    text(d,32,851,'Change score',24,WHITE,bold=True)
    for x,s,col in ((422,'Report A',GOLD),(662,'Report B',BLUE),(913,'Peak threshold   /   4.5',MUTED)):
        d.line((x,852,x+32,852),col,4)
        text(d,x+45,851,s,21,col)
    def xy(t,v):
        return 90+74*t,1014-23*v
    for v in (0,2,4.5):
        x,y = xy(0,v)
        d.line((x,y,*xy(16,v)),MUTED if v==LIMIT else LINE,2)
        text(d,x-12,y,str(v),19,MUTED,right=True)
    for tick in (0,4,7,10,13,16):
        x,y = xy(tick,0)
        text(d,x-8,y+32,str(tick)+' s',19,MUTED)
    if t>=7:
        x,y = xy(7,0)
        d.line((x,886,x,y),WHITE,2)
    for key,_,col in ARMS:
        hist = tracks[key]
        for a,b in zip(hist,hist[1:]):
            if a['score'] is not None and b['score'] is not None:
                d.line((*xy(a['time'],a['score']),*xy(b['time'],b['score'])),col,4)
                if b['response']:
                    x,y = xy(b['time'],b['score'])
                    d.ellipse((x-7,y-7,x+7,y+7),col)
    x,y = xy(t,0)
    d.line((x,886,x,y),MUTED,1)


def render(raw,frame,hist,t,credit):
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    d.rectangle((1330,74,1919,1079),fill=PANEL)
    text(d,32,42,'KDAB',32,TEAL,bold=True)
    text(d,164,42,'One departure, two simulated ADS-B feeds',31,WHITE,bold=True)
    text(d,1307,42,'B737-900     /     SQUALL     /     SIMULATION',20,MUTED,right=True,bold=True)
    text(d,X,42,'EXPOSURE',19,MUTED,bold=True)
    text(d,1890,42,f'{t:05.2f} s',29,WHITE,bold=True,right=True)
    page.paste(raw,(32,92))
    for x,w,y,h,s in ((50,440,109,46,'MicaPlex rooftop   /   30 fps   /   720p'),
                      (50,442,760,37,credit)):
        d.rounded_rectangle((x,y,x+w,y+h),6,fill=BG)
        text(d,x+18,y+h/2,s,19,WHITE,bold=y==109)
    ids = {v[-1]['track'] for v in hist.values() if v and v[-1]['track'] is not None}
    obs = next((o for o in frame['observations'] if o['track'] in ids),None)
    if obs:
        x,y = obs['center_px']
        corners(d,32+x,92+y,.61*obs['width_px'],max(38,.68*obs['height_px']),TEAL)
        left,top = max(0,min(920,round(x)-136)),max(0,min(560,round(y)-80))
        page.paste(raw.crop((left,top,left+360,top+160)).resize((540,240),Image.Resampling.LANCZOS),(X,144))
        ax,ay = obs['anchor_px']
        corners(d,X+(ax-left)*1.5,144+(ay-top)*1.5,15,15,TEAL)
    text(d,X,117,'OPTICAL TRACK    /    LATEST REPORTS AT 5 Hz',19,MUTED,bold=True)
    text(d,X,416,'[  ]   Optical',21,TEAL,bold=True)
    for i,(key,seed,col) in enumerate(ARMS):
        history = hist[key]
        text(d,X+198+178*i,416,'Report '+key,21,col,bold=True)
        if obs and history:
            u,v = history[-1]['xy']
            u,v = X+(u-left)*1.5,144+(v-top)*1.5
            if X+14<u<1876 and 158<v<370:
                if i:
                    for c,w in ((BG,7),(col,4)):
                        d.ellipse((u-8,v-8,u+8,v+8),outline=c,width=w)
                else:
                    diamond = [(u-12,v),(u,v-12),(u+12,v),(u,v+12),(u-12,v)]
                    for c,w in ((BG,7),(col,4)):
                        d.line(diamond,c,w)
        y = 660+163*i
        text(d,X,y,'FEED '+key,21,col,bold=True)
        first = next((a for a in history if a['response']),None)
        score = max((a['score'] for a in history if a['score'] is not None),default=None)
        text(d,1890,y,'Peak score   '+(f'{score:.2f}' if score is not None else '—'),23,col,right=True)
        if first:
            u,v = first['response']['right_up_m']
            title = f"Alert after {first['time']-7:.2f} s"
            detail = f'{u:+.1f} m right     {v:+.1f} m up'
        else:
            title,detail = 'No alert so far','Waiting for a confirmed peak'
            if t>9:
                title,detail = 'Missed the 2 s target','Score stayed below 4.5'
        text(d,X,y+47,title,31,WHITE,bold=True)
        text(d,X,y+94,detail,23,MUTED)
    for y in (454,620,784,950):
        d.line((X,y,1890,y),LINE,2)
    text(d,X,496,'SIMULATED POSITION CHANGE',19,MUTED,bold=True)
    text(d,X,542,'25 m right in both feeds' if t>=7 else 'Shift starts at 7 s',31,WHITE,bold=True)
    text(d,X,586,'Different 3 m noise and sampling times',22,WHITE)
    text(d,X,990,'The camera frames are identical.',24,WHITE,bold=True)
    text(d,X,1031,'Markers use the latest available packet.',21,MUTED)
    graph(d,hist,t)
    return page


def chart():
    verify()
    data = rows(METRICS/'block_891/summary.csv')
    study_rows = [r for r in data if r['scope']=='all' and r['case']=='side25']
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    text(d,90,83,'KDAB    /    SYNTHETIC CAMERA REPLAY',28,TEAL,bold=True)
    text(d,1830,83,'DEVELOPMENT     /     BLOCK 891',26,MUTED,right=True)
    text(d,90,187,'How often did we measure the 25 m shift?',62,WHITE,bold=True)
    text(d,90,271,'Correct direction and at most 5 m vector error within 2 s, with a verified track and a quiet control.',32,WHITE)
    for x,label in ((90,'REPORT ERRORS'),(635,'BASELINE     /     ANGLE60'),(1260,'WITH THE EXTRA PEAK TEST')):
        text(d,x,370,label,24,MUTED,bold=True)
    for i,(profile,label) in enumerate((('nominal','Nominal, 3 m'),('quick','Fast, 3 m'),('middle6','Moderate, 6 m'),
                                       ('slow','Slow, 6 m'),('switch','3 m to 6 m'))):
        y = 454+i*96
        text(d,90,y,label,35,GOLD if i==1 else WHITE,bold=True)
        for x,m,col in ((635,'angle60',MUTED),(1260,METHOD,TEAL)):
            row, = [r for r in study_rows if r['method']==m and r['profile']==profile]
            n,h = int(row['stations']),int(row['accurate'])
            d.rectangle((x,y-15,x+290,y+15),LINE)
            if h:
                d.rectangle((x,y-15,x+round(290*h/n),y+15),col)
            text(d,x+332,y,f'{h} / {n}',32,col,bold=True)
    d.line((90,914,1830,914),LINE,2)
    text(d,90,966,'24 synthetic clips × 12 report draws per condition. The same footage appears in multiple trials.',31,WHITE)
    text(d,90,1021,'The two feeds shown were selected to illustrate one hit and one miss.',30,MUTED)
    return page


def pictures(rec,frames,tracks):
    src = rec.frames(decoder_threads=1)
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    try:
        for i in range(STOP):
            j,bgr = next(src)
            if i!=j:
                raise ValueError('wrong frame')
            if i<START:
                continue
            raw = Image.fromarray(cv2.cvtColor(rec.crop(bgr),cv2.COLOR_BGR2RGB))
            visible = {k:[row for row in v if row['frame']<=i] for k,v in tracks.items()}
            yield render(raw,frames[i],visible,float(rec.scene[i]-rec.scene[0]),credit)
    finally:
        src.close()


def review(path):
    src = cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    samples = (54,178,198,332,411,719)
    sheet = Image.new('RGB',(1280,1080))
    try:
        if abs(src.get(cv2.CAP_PROP_FPS)-30)>1.e-6:
            raise ValueError('unexpected frame rate')
        for i in range(END):
            ok,bgr = src.read()
            if not ok or bgr.shape!=(1080,1920,3):
                raise ValueError('invalid frame')
            if i in samples:
                j = samples.index(i)
                rgb = cv2.cvtColor(cv2.resize(bgr,(640,360),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2RGB)
                sheet.paste(Image.fromarray(rgb),(640*(j%2),360*(j//2)))
        if src.read()[0]:
            raise ValueError('extra frames')
        return sheet
    finally:
        src.release()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    rec,frames,tracks = paired(root)
    card = chart()
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/'KDAB_Paired_Reports.mp4'
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for page in pictures(rec,frames,tracks):
                proc.stdin.write(page.tobytes())
            frozen = card.tobytes()
            for _ in range(END-(STOP-START)):
                proc.stdin.write(frozen)
            proc.stdin.close()
            if proc.wait():
                raise ValueError('encoding failed')
        review(path).save(dest/'review.jpg',quality=95)
        card.save(dest/'results.png')
        write_once(dest/'timeline.json',tracks)
        write_once(dest/'receipt.json',dict(code=digest(Path(__file__)),capture=digest(rec.path/'Live.mp4'),
                   archive=digest(METRICS/'block_891/manifest.json'),clip=CLIP,arms=ARMS,frames=END,fps=30,
                   files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    encode(args.root,args.out)
