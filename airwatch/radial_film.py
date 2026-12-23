"""Render the fixed DA42 demonstration using cached synthetic pixels and verified measurements."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

import cv2
from PIL import Image,ImageDraw

from .evidence_film import BG,PANEL,LINE,WHITE,TEAL,GOLD,MUTED,X,FPS,N,text,at,corners
from .native_pair import name
from .recordings import read,STORE,Recording
from .replay_check import replay,heavy,SAMPLES
from .unified_stream import stream,ArrivalQueue,lines
from .reserve_protocol import digest,write_once
from .step_replay import verified_clip
from .evidence_archive import decoded


def timeline(root):
    start,ps,vs,_ = replay('heavy','A')
    clip = verified_clip(root/'Cadence836','WX_Heavy_departure_DA42')
    source = read(root/'NativePair811/plan.json')['sources'][name('DA42','departure','stock',1280)]
    rec = Recording(STORE/source['path'])
    if (rec.fps!=30 or rec.lenses[0].w!=1280 or start!=rec.scene[0] or len(clip['optical'])!=N
            or any(abs(a['t']-b)>1.e-6 for a,b in zip(clip['optical'],rec.scene[:N],strict=True))):
        raise ValueError('different source film')
    position = [dict(when=when,t=r['t']-start,track=r['track'],support=r['support'],
                     active=r['regions']['fast'].get('persistent')) for when,r in ps]
    velocity = [dict(when=v['decision_s']-start,t=v['t']-start,conflict=v['scale_conflict'],
                     **{k:v[k]['score_mps'] for k in ('reported','span')})
                for v in vs if v.get('scale_conflict') is not None]
    if any(p['active'] for p in position) or len(velocity)!=68 or sum(v['conflict'] for v in velocity)!=30:
        raise ValueError('unexpected measurements')
    with (SAMPLES/'heavy.jsonl').open(encoding='utf8') as f:
        releases = [row['decision_s']-start for row in stream(lines(f),ArrivalQueue(),'A')
                    if row['t'] is not None]
    if len(releases)!=N or velocity[-1]['when']>releases[-1]:
        raise ValueError('misaligned output clock')
    return rec,clip,position,velocity,releases


def graph(d,values,clock):
    left,bottom = 92,1010
    def xy(t,y):
        return left+74*t,bottom-30*y
    text(d,32,851,'Transverse velocity discrepancy',24,WHITE,bold=True)
    for x,msg,col in ((556,'Reported range',GOLD),(820,'Optical span',TEAL),(1056,'2 m/s threshold',MUTED)):
        d.line((x,850,x+32,850),col,4)
        text(d,x+44,850,msg,20,col)
    for level in (0,2,4):
        x,y = xy(0,level)
        d.line((x,y,*xy(16,level)),MUTED if level==2 else LINE,2)
        text(d,x-12,y,str(level),19,MUTED,right=True)
    for tick in (0,4,8,12,16):
        x,y = xy(tick,0)
        text(d,x-8,y+32,str(tick)+' s',18,MUTED)
    for k,col in (('reported',GOLD),('span',TEAL)):
        for a,b in zip(values,values[1:]):
            if b['when']-a['when']<.3:
                d.line((*xy(a['when'],a[k]),*xy(b['when'],b[k])),col,4)
    x,y = xy(clock,0)
    d.line((x,884,x,y),WHITE,2)


def render(image,obs,p,values,t,credit):
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    d.rectangle((1330,74,1919,1079),fill=PANEL)
    text(d,32,42,'KDAB',32,TEAL,bold=True)
    text(d,164,42,'A shift along the sightline',31,WHITE,bold=True)
    text(d,1307,42,'DA42     /     HEAVY RAIN     /     SIMULATION',20,MUTED,right=True,bold=True)
    text(d,X,42,'RECEIVER CLOCK',19,MUTED,bold=True)
    text(d,1890,42,f'{t:05.2f} s',29,WHITE,bold=True,right=True)
    page.paste(image,(32,92))
    d.rounded_rectangle((50,109,448,156),6,fill=BG)
    text(d,70,133,'MicaPlex rooftop   /   30 fps   /   720p',20,WHITE,bold=True)
    d.rounded_rectangle((50,760,450,797),5,fill=BG)
    text(d,70,778,credit,17,WHITE)
    text(d,X,117,'OPTICAL TRACK    /    2.5x CROP',19,MUTED,bold=True)
    if obs:
        x,y = obs['center_px']
        corners(d,32+x,92+y,obs['width_px']*.63,32,TEAL)
        left,top = max(0,min(1064,round(x)-108)),max(0,min(624,round(y)-48))
        crop = image.crop((left,top,left+216,top+96)).resize((540,240),Image.Resampling.LANCZOS)
        page.paste(crop,(X,144))
    else:
        text(d,X,262,'Acquiring optical track',26,MUTED)
    changed = p is not None and p['t']>=7.
    text(d,X,430,'INJECTED REPORT CHANGE',19,MUTED,bold=True)
    text(d,X,477,'+150 m along the sightline' if changed else 'Baseline with noise',30,GOLD if changed else WHITE,bold=True)
    text(d,X,523,'+10 m/s along ground travel' if changed else 'Change begins at 7 s',23,WHITE)
    d.line((X,567,1890,567),LINE,2)
    text(d,X,607,'POSITION CHECK    /    FAST',19,MUTED,bold=True)
    text(d,X,655,'No position alert' if p and p['active'] is False else 'Building history',31,TEAL,bold=True)
    text(d,X,704,'Depth can change with no change in bearing.',21,WHITE)
    d.line((X,744,1890,744),LINE,2)
    text(d,X,787,'VELOCITY CHECK    /    5 Hz',19,MUTED,bold=True)
    v = values[-1] if values and t-values[-1]['when']<.32 else None
    for y,k,title,col in ((839,'reported','Reported range',GOLD),(891,'span','Optical span',TEAL)):
        text(d,X,y,title,25,col)
        val = f'{v[k]:.2f} m/s' if v else 'Pending'
        text(d,1890,y,val,25,WHITE,right=True,bold=True)
    text(d,X,966,'Threshold decisions disagree' if v and v['conflict'] else
         'Threshold decisions agree' if v else 'Waiting for both estimates',26,GOLD if v and v['conflict'] else WHITE,bold=True)
    count = sum(x['conflict'] for x in values)
    text(d,X,1022,f'{count} disagreements in {len(values)} paired checks',21,MUTED)
    graph(d,values,t)
    return page


def pictures(rec,clip,ps,vs,releases):
    src = rec.frames(decoder_threads=1)
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    pt,vt = ([v['when'] for v in a] for a in (ps,vs))
    try:
        for i in range(N):
            frame,bgr = next(src)
            if i!=frame:
                raise ValueError('frame mismatch')
            t = releases[i]
            j,k = at(pt,t),at(vt,t)
            p = ps[j] if j is not None else None
            values = [] if k is None else vs[:k+1]
            record = clip['optical'][i]
            obs = next((o for o in record['observations'] if p and o['track']==p['track']),None)
            if obs is not None and clip['targets'][i][record['observations'].index(obs)]!='DA42':
                raise ValueError('incorrect displayed track')
            rgb = Image.fromarray(cv2.cvtColor(rec.crop(bgr),cv2.COLOR_BGR2RGB))
            yield render(rgb,obs,p,values,t,credit)
    finally:
        src.close()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    rec,clip,ps,vs,releases = timeline(root)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/'KDAB_DA42_Radial.mp4'
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for page in pictures(rec,clip,ps,vs,releases):
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait():
                raise ValueError('encoding failed')
        decoded(path)
        write_once(dest/'timeline.json',dict(position=ps,velocity=vs,releases=releases))
        write_once(dest/'receipt.json',dict(code=digest(Path(__file__)),capture=digest(rec.path/'Live.mp4'),
            summary=heavy(),frames=N,fps=FPS,files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    encode(args.root,args.out)
