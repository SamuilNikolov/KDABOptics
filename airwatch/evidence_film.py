"""Encode a single, clock-aligned 16 s evidence pass. Only cached local imagery is used."""
import argparse
from bisect import bisect_right
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
from PIL import Image,ImageDraw

from . import evidence_pass
from .mount_demo import text
from .recordings import read
from .reserve_protocol import digest, write_once

W,H = 1920,1080
FPS,N = 30,480
BG = '#0c131b'
PANEL = '#131f2a'
LINE = '#314352'
MUTED = '#a7bcc9'
WHITE = '#f5f9fb'
TEAL = '#5ff1cc'
GOLD = '#ffca6b'
RED = '#ff8177'
BLUE = '#91baff'
X = 1350


def at(times,t):
    i = bisect_right(times,t)-1
    return i if i>=0 else None


def label(d,x,y,msg,color=WHITE):
    text(d,x,y,msg,19,color,bold=True)


def corners(draw,x,y,w,h,color):
    for a,b in ((1,-1),(-1,-1),(1,1),(-1,1)):
        u,v = round(x+a*w),round(y+b*h)
        path = [(u-14*a,v),(u,v),(u,v-11*b)]
        draw.line(path,BG,6)
        draw.line(path,color,3)


def sensor(page,d,raw,record,p,credit):
    page.paste(raw,(32,92))
    for o in record['observations']:
        if o['track']!=p['track']:
            continue
        x,y = o['anchor_px']
        w = .55*o['width_px']
        corners(d,x+32,y+92,w,46,TEAL)
        d.rounded_rectangle((x+32-w,y+9,x+92-w,y+39),radius=5,fill=BG)
        label(d,x+44-w,y+23,'T%02d'%o['track'],TEAL)
    d.rounded_rectangle((52,112,451,157),6,fill=BG)
    label(d,68,134,'CAM 01    /    MicaPlex rooftop    /    30 fps')
    d.rounded_rectangle((1088,112,1292,157),6,fill=BG)
    label(d,1106,134,f"Exposure  {record['stamp']:05.2f} s")
    d.rounded_rectangle((52,756,413,794),5,fill=BG)
    text(d,67,774,credit,17,WHITE)
    d.rounded_rectangle((858,756,1292,794),5,fill=BG)
    text(d,1274,774,'Synthetic image   /   A320neo   /   Squall',19,WHITE,right=True)


def snapshot(page,d,image,row):
    # Both projections, the anchor and the inset pixels are from the same
    # exposure. The crop follows the observed image position, never the truth.
    x,y = row['optical'] or row['projected']
    left = max(0,min(980,round(x)-134))
    top = max(0,min(590,round(y)-77))
    inset = image.crop((left,top,left+300,top+130)).resize((540,234),Image.Resampling.LANCZOS)
    page.paste(inset,(X,132))
    def px(key):
        a,b = row[key]
        return X+(a-left+.5)*1.8-.5,132+(b-top+.5)*1.8-.5
    a,b = px('actual')
    u,v = px('projected')
    if row['optical']:
        i,j = px('optical')
        if abs(u-i)>40:
            for n in range(2,18,2):
                d.line([(i+(u-i)*k/20,j+(v-j)*k/20) for k in (n,n+1)],BG,3)
        corners(d,i,j,24,24,TEAL)
    for w,col in ((7,BG),(3,WHITE)):
        d.line((a-8,b,a+8,b),col,w)
        d.line((a,b-8,a,b+8),col,w)
    diamond = [(u-16,v),(u,v-16),(u+16,v),(u,v+16),(u-16,v)]
    d.line(diamond,BG,7)
    d.line(diamond,GOLD,4)
    label(d,X,106,'MATCHED EXPOSURE')
    text(d,1889,106,f"{row['stamp']:05.2f} s    /    5 Hz",20,MUTED,right=True)
    for x,msg,col in ((X,'[  ]  Optical',TEAL),(X+172,'+  Sim truth',WHITE),(X+393,'Report',GOLD)):
        label(d,x,397,msg,col)
    d.line([(X+364,398),(X+373,389),(X+382,398),(X+373,407),(X+364,398)],GOLD,3)


def plot(d,records,now):
    text(d,32,854,'Across the sightline',27,WHITE,bold=True)
    for u,s,c in ((404,'True shift',GOLD),(655,'Optical estimate  /  2 s',TEAL),(999,'Lower bound',BLUE)):
        d.line((u,856,u+32,856),c,4)
        text(d,u+46,854,s,19,c,bold=True)
    x = lambda t: 112+round(1180*t/16.5)
    y = lambda m: 1024-round(4.3*m)
    for m in (0,10,20,30):
        d.line((112,y(m),1292,y(m)),LINE,1)
        text(d,90,y(m),f'{m} m',17,MUTED,right=True)
    for t in (0,4,8,12,16):
        text(d,x(t)-8,1051,f'{t} s',17,MUTED)
    for k,c in [('truth_m',GOLD),('lower_m',BLUE),('measured_m',TEAL)]:
        pts = []
        for row in records:
            if row[k] is not None:
                pt = x(row['when']),y(row[k])
                if pts:
                    pts.append((pt[0],pts[-1][1]))
                pts.append(pt)
        if pts:
            pts.append((x(now),pts[-1][1]))
            d.line(pts,c,7 if k=='truth_m' else 4)
            u,v = pts[-1]
            d.ellipse((u-5,v-5,u+5,v+5),fill=c)
    for a,b in zip(records,records[1:]):
        if b['persistent'] and not a['persistent']:
            u = x(b['when'])
            d.line((u,892,u,1026),RED,2)
            text(d,u+9,898,f"Alert  {b['when']:.2f} s",17,RED,bold=True)


def panel(d,p,height):
    d.line((X,428,1890,428),LINE,2)
    alarm = p['persistent']
    status,col = (('Spatial mismatch',RED) if alarm else
                  ('Acquiring track',MUTED) if alarm is None else ('No active alert',TEAL))
    d.ellipse((X,464,X+14,478),fill=col)
    text(d,X+29,468,status,34,col,bold=True)
    link = {'unique':'Unique match','history_only':'Prior link only',
            'none':'No match','competing':'Competing tracks'}[p['support']]
    text(d,1890,470,link,19,MUTED,right=True)
    for x,title,key,c in ((X,'TRUE TRANSVERSE','truth_m',GOLD),(X+270,'2 s ESTIMATE','measured_m',TEAL)):
        label(d,x,539,title,MUTED)
        value = '—' if p[key] is None else f"{p[key]:.1f} m"
        text(d,x,591,value,47,c,bold=True)
    _,n,h = p['injected_enu_m']
    change = f'North {n:+.0f} m    /    Up {h:+.0f} m' if p['truth_m']>1 else 'Original position'
    text(d,X,665,'Test input',21,MUTED)
    text(d,1890,665,change,21,WHITE,right=True,bold=True)
    d.line((X,706,1890,706),LINE,2)
    label(d,X,748,'HEIGHT DIFFERENCE    /    6 s FIT')
    if height is None:
        text(d,X,813,'Waiting for optical history',29,MUTED)
        text(d,X,882,'The estimate needs six seconds of reports',21,MUTED)
        text(d,X,915,'and one more second of camera frames.',21,MUTED)
    else:
        text(d,X,815,f"{height['estimate']:+.1f} m",43,WHITE,bold=True)
        text(d,1890,816,f"{height['first']:.1f} – {height['stamp']:.1f} s",22,MUTED,right=True)
        text(d,X,876,'Assumed ground error',19,MUTED)
        text(d,1890,876,'Height interval',19,MUTED,right=True)
        for yy,k in [(916,50),(955,500)]:
            lo,hi = height['low'+str(k)],height['high'+str(k)]
            text(d,X,yy,f'Up to {k} m',21,WHITE)
            text(d,1890,yy,f'{lo:+.1f} to {hi:+.1f} m',21,TEAL if lo>0 or hi<0 else WHITE,right=True,bold=True)
        text(d,X,1014,f"{height['history']} of {height['samples']} reports rely on the prior link",20,MUTED)


def render(raw,detail,record,history,height,when,credit):
    page = Image.new('RGB',(W,H),BG)
    d = ImageDraw.Draw(page)
    d.rectangle((1330,74,1919,1079),fill=PANEL)
    text(d,32,41,'KDAB',32,TEAL,bold=True)
    text(d,166,41,'Optical track vs. simulated ADS-B',30,WHITE,bold=True)
    text(d,1306,42,'S04     /     DEPARTURE     /     250 ms BUFFER',18,MUTED,right=True,bold=True)
    text(d,X,42,'RECEIVER CLOCK',18,MUTED,bold=True)
    text(d,1890,41,f'{when:05.2f} s',30,WHITE,bold=True,right=True)
    sensor(page,d,raw,record,history[-1],credit)
    snapshot(page,d,detail,history[-1])
    panel(d,history[-1],height)
    plot(d,history,when)
    return page


def pictures(rec,video,rows,heights):
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    clocks = [[v['when'] for v in array] for array in (video,rows,heights)]
    frames = rec.frames(decoder_threads=1)
    latest = -1
    cache = {}
    try:
        for i in range(N):
            when = video[0]['when']+i/FPS
            f,j,h = [at(t,when) for t in clocks]
            record = video[f]
            while latest<record['frame']:
                latest,bgr = next(frames)
                cache[latest] = Image.fromarray(cv2.cvtColor(rec.crop(bgr),cv2.COLOR_BGR2RGB))
            still = rows[j]['frame']
            for key in list(cache):
                if key<still:
                    del cache[key]
            yield render(cache[latest],cache[still],record,rows[:j+1],
                         None if h is None else heights[h],when,credit)
    finally:
        frames.close()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    rec,video,rows,heights,identity = evidence_pass.compare(root)
    summary = evidence_pass.summary(rows,heights)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/'KDAB_Optical_Check.mp4'
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for i,page in enumerate(pictures(rec,video,rows,heights)):
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait() or i+1!=N:
                raise ValueError('incomplete encode')
        write_once(dest/'timeline.json',dict(position=rows,height=heights))
        write_once(dest/'receipt.json',dict(inputs=identity,summary=summary,frames=N,fps=FPS,
                   code=digest(Path(__file__)),comparison=digest(Path(evidence_pass.__file__)),
                   files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)
    return summary


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    print(json.dumps(encode(args.root,args.out),indent=2))
