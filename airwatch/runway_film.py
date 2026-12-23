"""Verified local replay of a conditional slant-distance comparison in heavy rain."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
from PIL import Image,ImageDraw

from . import radial_film as original,runway_stream,runway_bounds
from .arrival import ArrivalQueue,lines
from .evidence_archive import decoded
from .evidence_film import BG,PANEL,LINE,WHITE,TEAL,GOLD,MUTED,X,FPS,N,text,at,corners
from .recordings import read
from .reserve_protocol import digest,write_once

WIDTHS = (10,25)
TITLE = 'KDAB_Runway_Depth.mp4'


def measurements(root):
    rec,clip,ps,_,releases = original.timeline(root)
    source = original.SAMPLES/'heavy.jsonl'
    start = rec.scene[0]
    with source.open(encoding='utf8') as f:
        events = list(lines(f))
    tracks = [list(runway_stream.stream(events,ArrivalQueue(),'A',w,'clock')) for w in WIDTHS]
    report = []
    for a,b,p in zip(*tracks,ps,strict=True):
        if (a['t']!=b['t'] or a['decision_s']!=b['decision_s'] or a['exposure_s']!=b['exposure_s']
                or a['simulated_flush'] or a['identity_assigned'] or b['identity_assigned']
                or abs(a['t']-start-p['t'])>1.e-6 or p['active'] or a['status']!=b['status']):
            raise ValueError('different measurement streams')
        report.append(dict(t=a['t']-start,when=a['decision_s']-start,exposure=a['exposure_s']-start,
                           bounds=[r['channels'].get('range') for r in (a,b)]))
    positives = [[p for p in report if p['bounds'][i] and p['bounds'][i]['persistent_sign']]
                 for i in range(2)]
    first = positives[0][0]
    lo,hi = first['bounds'][0]['difference_m']
    if (len(report)!=80 or sum(bool(p['bounds'][0]) for p in report)!=78 or len(positives[0])!=15
            or positives[1] or abs(first['when']-7.72)>1.e-5 or abs(lo-38.92)>.01 or abs(hi-317.6)>.01
            or report[-1]['when']>releases[-1]):
        raise ValueError('unexpected signed intervals')
    return rec,clip,ps,releases,report


def interval(d,values,truth):
    x = lambda m: 240+(m+350)*1.085
    text(d,32,851,'Reported minus optical distance',25,WHITE,bold=True)
    text(d,1310,851,'All measured directions    /    12 m position allowance    /    ±250 ms',19,MUTED,right=True)
    for a in (-300,-150,0,150,300,450):
        d.line((x(a),886,x(a),1007),WHITE if a==0 else LINE,2)
        text(d,x(a)+20,1034,str(a)+' m',17,MUTED,right=True)
    for j,(w,v) in enumerate(zip(WIDTHS,values,strict=True)):
        y = 920+58*j
        text(d,32,y,f'±{w} m strip',22,WHITE,bold=True)
        if not v:
            continue
        l,h = v['difference_m']
        if l< -350. or h>450.:
            raise ValueError('interval outside graph')
        color = TEAL if v['persistent_sign'] else MUTED
        d.line((x(l),y,x(h),y),color,9)
        for a in (l,h):
            d.ellipse((x(a)-7,y-7,x(a)+7,y+7),fill=color)
        text(d,1312,y,f'{l:+.0f} to {h:+.0f} m',22,color,right=True,bold=True)
    if truth is not None:
        d.line((x(truth),883,x(truth),1007),GOLD,3)
        for y in (920,978):
            d.ellipse((x(truth)-7,y-7,x(truth)+7,y+7),fill=GOLD)


def render(image,obs,clock,p,credit):
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    d.rectangle((1330,74,1919,1079),fill=PANEL)
    text(d,32,42,'KDAB',32,TEAL,bold=True)
    text(d,155,42,'When the reported aircraft moves farther away',30,WHITE,bold=True)
    text(d,1307,42,'DA42    /    HEAVY RAIN    /    SIMULATION',20,MUTED,right=True,bold=True)
    text(d,X,42,'RECEIVER CLOCK',19,MUTED,bold=True)
    text(d,1890,42,f'{clock:05.2f} s',28,WHITE,bold=True,right=True)
    page.paste(image,(32,92))
    d.rounded_rectangle((48,109,444,153),6,fill=BG)
    text(d,66,131,'MicaPlex rooftop   /   30 fps   /   720p',20,WHITE,bold=True)
    d.rounded_rectangle((46,760,455,798),5,fill=BG)
    text(d,67,780,credit,17,WHITE)
    text(d,X,117,'TRACK DETAIL   /   2.5×',19,MUTED,bold=True)
    if obs is not None:
        x,y = obs['center_px']
        corners(d,32+x,92+y,obs['width_px']*.63,32,TEAL)
        left,top = max(0,min(1064,round(x)-108)),max(0,min(624,round(y)-48))
        page.paste(image.crop((left,top,left+216,top+96)).resize((540,240),Image.Resampling.LANCZOS),(X,144))
    else:
        text(d,X,262,'Acquiring optical track',26,MUTED)
    truth = None if not p else 150 if p['t']>=7. else 0
    values = p['bounds'] if p else [None,None]
    interval(d,values,truth)
    text(d,X,429,'SIMULATED DISTANCE SHIFT',19,MUTED,bold=True)
    text(d,X,478,'+150 m along the sightline' if truth else 'Shift starts at 7 s',31,GOLD,bold=True)
    text(d,X,526,'Bearing alone shows no persistent change.',21,WHITE)
    d.line((X,566,1890,566),LINE,2)
    text(d,X,610,'ASSUMED RUNWAY CORRIDOR',19,MUTED,bold=True)
    for j,(w,v) in enumerate(zip(WIDTHS,values,strict=True)):
        y = 663+65*j
        positive = v and v['persistent_sign']==1
        msg = 'Farther away' if positive else 'Unresolved' if v else 'No estimate'
        text(d,X,y,f'±{w} m',25,WHITE,bold=True)
        text(d,1890,y,msg,26,TEAL if positive else MUTED,right=True,bold=True)
    text(d,X,793,'Three same-sign intervals required.',21,MUTED)
    d.line((X,839,1890,839),LINE,2)
    text(d,X,882,'WHY THE STRIP MATTERS',19,MUTED,bold=True)
    for y,line in [(929,'A wider strip allows more possible distances.'),
                   (969,'The aircraft must be above the chosen strip.'),
                   (1009,'An incorrect assumption can give a false sign.')]:
        text(d,X,y,line,21,WHITE)
    return page


def pictures(inputs):
    rec,clip,ps,releases,report = inputs
    src = rec.frames(decoder_threads=1)
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    times = [p['when'] for p in report]
    linked = [p['when'] for p in ps]
    try:
        for i,t in enumerate(releases):
            frame,bgr = next(src)
            if frame!=i:
                raise ValueError('unexpected camera frame')
            j,k = at(times,t),at(linked,t)
            linked_id = None if k is None else ps[k]['track']
            obs = None
            for o,label in zip(clip['optical'][i]['observations'],clip['targets'][i],strict=True):
                if linked_id is not None and o['track']==linked_id:
                    if label!='DA42':
                        raise ValueError('unverified display crop')
                    obs = o
            rgb = Image.fromarray(cv2.cvtColor(rec.crop(bgr),cv2.COLOR_BGR2RGB))
            yield render(rgb,obs,t,None if j is None else report[j],credit)
    finally:
        src.close()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    inputs = measurements(root)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/TITLE
        sheet = Image.new('RGB',(1280,720),BG)
        samples = (125,236,278,430)
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for i,page in enumerate(pictures(inputs)):
                if i in samples:
                    j = samples.index(i)
                    sheet.paste(page.resize((640,360),Image.Resampling.LANCZOS),(640*(j%2),360*(j//2)))
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise ValueError('encoding failed')
        decoded(path)
        sheet.save(dest/'review.jpg',quality=94)
        write_once(dest/'timeline.json',dict(reports=inputs[-1],releases=inputs[-2]))
        write_once(dest/'receipt.json',dict(code={p.name:digest(p) for p in
            (Path(__file__),Path(runway_bounds.__file__),Path(runway_stream.__file__),Path(original.__file__))},
            capture=digest(inputs[0].path/'Live.mp4'),events=digest(original.SAMPLES/'heavy.jsonl'),
            frames=N,fps=FPS,files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    encode(a.root,a.out)
