"""Synthetic MicaPlex landing with a live report change and three optional angle fields."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
from PIL import Image,ImageDraw

from . import body_pass,receiver,pose_stream,motion_stream
from .evidence_film import BG,PANEL,LINE,MUTED,TEAL,GOLD,BLUE,WHITE,text,corners
from .recordings import read
from .reserve_protocol import digest,write_once
from .runway_film import decoded

TITLE = 'KDAB_Aircraft_Comparison.mp4'


def chart(d,rows,t):
    text(d,32,860,'Rightward displacement',25,WHITE,bold=True)
    text(d,478,860,'Measured residual',21,TEAL,bold=True)
    text(d,763,860,'Simulated change',21,GOLD,bold=True)
    text(d,1312,860,'5 Hz reports',19,MUTED,right=True)
    def xy(a,m):
        return round(99+74.5*a),round(1001-2.8*m)
    for v in (-10,0,10,20,30):
        y = xy(0,v)[1]
        text(d,83,y,f'{v} m',16,MUTED,right=True)
        d.line((99,y,1291,y),LINE,1)
    for a in (0,2,4,6,8,10,12,14,16):
        text(d,xy(a,0)[0]-10,1051,str(a)+' s',17,MUTED)
    path = [xy(0,0),xy(min(7,t),0)]
    if t>=7:
        path += [xy(7,25),xy(t,25)]
    d.line(path,GOLD,4)
    for a,b in zip(rows,rows[1:]):
        if a['right'] is not None and b['right'] is not None:
            d.line((xy(a['stamp'],a['right']),xy(b['stamp'],b['right'])),TEAL,3)
    for r in rows:
        if r['right'] is not None:
            x,y = xy(r['stamp'],r['right'])
            d.ellipse((x-3,y-3,x+3,y+3),fill=TEAL)
    x = xy(t,0)[0]
    d.line((x,900,x,1030),WHITE,2)


def render(raw,frame,t,rows,i,credit):
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    text(d,32,45,'KDAB',31,TEAL,bold=True)
    text(d,155,45,'Comparing a 737 landing with its reported state',32,WHITE,bold=True)
    text(d,1887,45,'LIGHT RAIN     /     SYNTHETIC REPLAY     /     30 FPS',20,MUTED,right=True)
    left = max(0,round(230+.95*i+.00084*i*i)-320)
    top = 195
    view = raw.crop((left,top,left+640,top+360)).resize((1280,720),Image.Resampling.LANCZOS)
    page.paste(view,(32,92))
    last = rows[-1] if rows else {}
    active = t>=7.
    first = next((r for r in rows if r['step']),None)
    for o in frame['observations']:
        if o['track']==last.get('track'):
            u,v = o['center_px']
            x,y = round(32+2*(u-left)),round(92+2*(v-top))
            w,h = o['width_px']+15,o['height_px']+14
            corners(d,x,y,w,h,TEAL)
            d.rectangle((x-w,y-h-50,x-w+232,y-h-12),BG)
            text(d,x-w+12,y-h-32,'Optical   /   '+(o.get('visual_model') or 'Unclassified'),19,TEAL,bold=True)
    d.rectangle((52,111,564,157),BG)
    text(d,66,134,f'MicaPlex    /    2× crop    /    Exposure {t:05.2f} s',22,WHITE,bold=True)
    d.rectangle((32,771,487,812),BG)
    text(d,50,791,credit,17,WHITE)
    d.rectangle((1336,92,1888,1044),PANEL)
    x,r = 1363,1860
    text(d,x,132,'POSITION REPORT',19,MUTED,bold=True)
    text(d,x,191,'25 m right' if active else 'No added shift',40,GOLD if active else WHITE,bold=True)
    text(d,x,244,'Current link',21,MUTED)
    link = last.get('support','none')
    text(d,r,244,dict(none='No match',unique='Unique',history_only='Historical',competing='Contested')[link],
         22,TEAL if link=='unique' else WHITE,bold=True,right=True)
    d.line((x,281,r,281),LINE,2)
    text(d,x,322,'FIRST MEASURED STEP',19,TEAL,bold=True)
    if first:
        a,b = first['step']
        text(d,x,378,f'{a:+.1f} m right     {b:+.1f} m up',29,WHITE,bold=True)
        text(d,x,427,f"Released {first['decision']-7:.2f} s after shift, with 250 ms hold",20,MUTED)
    else:
        text(d,x,378,'No release yet',29,WHITE,bold=True)
        text(d,x,427,'Receiver holds camera data for 250 ms.',20,MUTED)
    d.line((x,470,r,470),LINE,2)
    text(d,x,510,'BODY ANGLES',19,BLUE,bold=True)
    text(d,x,550,'Optional simulator measurements',20,MUTED)
    text(d,x+294,614,'Added',20,GOLD,bold=True,right=True)
    text(d,r,614,'Measured',20,TEAL,bold=True,right=True)
    for j,(name,shift,v) in enumerate(zip(('Heading','Pitch','Roll'),body_pass.SHIFT,
                                           last.get('angles',[None]*3),strict=True)):
        y = 676+65*j
        text(d,x,y,name,25,WHITE)
        text(d,x+294,y,f'{shift:+.0f}°' if active else '0°',26,GOLD,bold=True,right=True)
        text(d,r,y,'—' if v is None else f'{v:+.1f}°',26,TEAL,bold=True,right=True)
    d.line((x,859,r,859),LINE,2)
    text(d,x,901,'Five-report median of reported minus',21,MUTED)
    text(d,x,934,'visual angles. A dash means the receiver',21,MUTED)
    text(d,x,967,'lacks a usable comparison window.',21,MUTED)
    chart(d,rows,t)
    return page


def pictures(rec,frames,packets,receipt):
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    source = rec.frames(decoder_threads=1)
    try:
        for i,f in enumerate(frames):
            j,raw = next(source)
            if i!=j:
                raise ValueError('different image index')
            image = Image.fromarray(cv2.cvtColor(rec.crop(raw),cv2.COLOR_BGR2RGB))
            yield render(image,f,f['t']-frames[0]['t'],[x for x in packets if x['index']<=i],i,credit)
    finally:
        source.close()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    inputs = body_pass.checked(root)
    packets = inputs[2]
    first = next(r for r in packets if r['step'])
    if (first['support']!='history_only' or first['stamp']<7.
            or any(not r['verified'] for r in packets if r['track'] is not None)):
        raise ValueError('example support changed')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/TITLE
        samples = (98,228,252,440)
        sheet = Image.new('RGB',(1280,720),BG)
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for i,page in enumerate(pictures(*inputs)):
                if i in samples:
                    j = samples.index(i)
                    sheet.paste(page.resize((640,360),Image.Resampling.LANCZOS),(640*(j%2),360*(j//2)))
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise ValueError('encoding failed')
        decoded(path)
        sheet.save(dest/'review.jpg',quality=96)
        write_once(dest/'timeline.json',packets)
        files = [Path(__file__),*(Path(m.__file__) for m in (body_pass,receiver,pose_stream,motion_stream))]
        write_once(dest/'receipt.json',dict(**inputs[3],code={p.name:digest(p) for p in files},
                   frames=480,fps=30,files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    encode(a.root,a.out)
