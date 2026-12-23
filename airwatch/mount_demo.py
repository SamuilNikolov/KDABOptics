"""Side-by-side render of verified moving and flow trials. No inference is run here."""
import argparse
from copy import copy
from functools import lru_cache
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from .mount_audit import MovingProjection,verify_inputs
from .mount_motion import virtual,transform,expose,extract
from .recordings import STORE,Recording,MODELS,evaluation_labels,read
from .reserve_protocol import ROOT,digest,write_once
from .reserve_run import verified
from .track_audit import hull
from .weather_fleet import measure

SHOTS = (('DA42_landing_stock',110,590,183),('DA62_departure_stock',300,335,229),
         ('DA42_landing_blue',306,170,218))
VIEWS = ('moving','flow')
COUNT = 150
W,H = 610,336
BG = '#0a1520'
WHITE = '#f0f6f9'
MUTED = '#b0c3d2'
GREEN = '#65efd0'
AMBER = '#ffc574'
RED = '#ff8986'


@lru_cache(None)
def font(size,bold):
    family = ('segoeuib.ttf','DejaVuSans-Bold.ttf','Arial Bold.ttf') if bold else (
        'segoeui.ttf','DejaVuSans.ttf','Arial.ttf')
    for name in family:
        try:
            return ImageFont.truetype(name,size)
        except OSError:
            continue
    raise ValueError('a TrueType sans serif font is required')


def text(draw,x,y,value,size,color=WHITE,*,bold=False,right=False):
    draw.text((x,y),value,font=font(size,bold),fill=color,anchor='rm' if right else 'lm')


def result(state,label):
    if state=='miss':
        return 'No detection',MUTED
    if state=='abstain':
        return 'Type withheld',AMBER
    if state=='wrong':
        return f'{label}   /   Wrong type',RED
    if state=='correct':
        return f'{label}   /   Correct',GREEN
    raise ValueError('unknown outcome')


def observations(rec,actor,mode,frames):
    preview = copy(rec)
    camera = MovingProjection(virtual(rec.lenses[0]),mode,frames)
    preview.lenses = {0:camera}
    gt = {m:evaluation_labels(preview,actor=m,hull=hull(m)) for m in MODELS}
    links = []
    _,obs = measure((preview,actor,gt),frames,links_out=links)
    association = {r['frame']:r['track'] for r in links if r['reference']==actor}
    displacement = camera.residuals()[:,0]
    for i,row in enumerate(frames):
        item = next((o for o in row['observations'] if o['track']==association.get(i)),None)
        state = obs[i,actor][0]
        if (item is None)!=(state=='miss'):
            raise ValueError('invalid assignment')
        yield dict(state=state,item=item,shift=row['shift'],motion=float(displacement[i]),
                   center=gt[actor]['center'][i],size=gt[actor]['size'][i])


def bracket(draw,x,y,item,left,top,color):
    cx,cy = item['center_px']
    cx,cy = x+cx-left,y+cy-top
    a,b = .55*item['width_px']+7,max(23,.65*item['height_px']+6)
    for sx in (-1,1):
        for sy in (-1,1):
            u,v = cx+sx*a,cy+sy*b
            if not (x+2<=u<x+W-2 and y+2<=v<y+H-2):
                continue
            corners = [(u-sx*15,v),(u,v),(u,v-sy*11)]
            draw.line(corners,fill=BG,width=5)
            draw.line(corners,fill=color,width=2)


def render(j,k,sensor,views,credit):
    clip,first,left,top = SHOTS[j]
    actor,phase,coat = clip.split('_')
    page = Image.new('RGB',(1280,720),BG)
    draw = ImageDraw.Draw(page)
    text(draw,20,32,'KDAB    /    MICAPLEX ROOFTOP',17,GREEN,bold=True)
    text(draw,1260,32,'SIMULATED HEAVY RAIN      /      30 FPS',17,MUTED,bold=True,right=True)
    title = f'{actor}   ·   {phase.capitalize()}   ·   {coat.capitalize()} finish'
    text(draw,20,78,title,32,bold=True)
    text(draw,1260,78,f'0{j+1}   /   03',22,WHITE,bold=True,right=True)
    for x,mode,label,color in [(20,'moving','Camera vibration',AMBER),(650,'flow','Optical flow stabilization',GREEN)]:
        row = views[mode][k]
        item = row['item']
        decision,c = result(row['state'],item['visual_model'] if item else None)
        text(draw,x,136,label,21,WHITE,bold=True)
        text(draw,x+W,136,decision,20,c,bold=True,right=True)
        image = extract(sensor,row['shift'])[top:top+H,left:left+W]
        if image.shape!=(H,W,3):
            raise ValueError('unexpected display crop')
        page.paste(Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB)),(x,162))
        if item:
            bracket(draw,x,162,item,left,top,c)
        text(draw,x,532,'Residual motion',19,MUTED)
        text(draw,x+W,532,f"{row['motion']:.2f} px",21,color,bold=True,right=True)
        for y in (559,589,619):
            draw.line((x,y,x+W-1,y),fill='#293e50',width=1)
        history = views[mode][:k+1]
        points = [(x+round((W-1)*i/(COUNT-1)),619-4*value['motion']) for i,value in enumerate(history)]
        if len(points)>1:
            draw.line(points,color,3)
        u,v = points[-1]
        draw.ellipse((u-4,v-4,u+4,v+4),fill=color)
        n = sum(r['state']=='correct' for r in history)
        text(draw,x,646,'Correct type so far',18,MUTED)
        text(draw,x+W,646,f'{n} / {k+1} frames',19,WHITE,bold=True,right=True)
    text(draw,20,689,credit,16,MUTED)
    text(draw,1260,689,'Matched exposures     /     Fixed crops     /     Motion scale 0–15 px',16,MUTED,right=True)
    draw.rectangle((0,716,round(1279*(j*COUNT+k+1)/(COUNT*len(SHOTS))),719),fill=GREEN)
    return page


def frames(folder):
    files = verify_inputs(folder)
    plan = read(folder/'plan.json')
    for j,(clip,first,left,top) in enumerate(SHOTS):
        rec = Recording(STORE/plan['sources'][clip]['path'])
        lens = virtual(rec.lenses[0])
        credit = read(rec.path/'trial.json')['maps']
        views = {}
        for mode in VIEWS:
            path,key,expected = files[clip,mode]
            records,checksum = verified(path,key)
            if checksum!=expected:
                raise ValueError('unexpected replay checksum')
            view = list(observations(rec,clip.split('_')[0],mode,records))[first:first+COUNT]
            for row in view:
                xy = row['center']-[left,top]
                half = row['size']/2
                if np.any(xy-half<0) or np.any(xy+half>[W,H]) or row['motion']>15:
                    raise ValueError('display crops an aircraft or motion history')
            views[mode] = view
        for i,image in rec.frames(decoder_threads=1):
            if i<first:
                continue
            if i>=first+COUNT:
                break
            Hmap = transform(rec.lenses[0],lens,rec.scene[i]-rec.scene[0])
            sensor = expose(rec.crop(image),Hmap)
            yield j,i-first,render(j,i-first,sensor,views,credit)


def encode(source,dest):
    if dest.exists() or not (source/'audit/receipt.json').is_file():
        raise ValueError('provide an audited replay and a fresh output')
    cv2.setNumThreads(1)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'demo'
        stage.mkdir()
        path = stage/'KDAB_Mount_Comparison.mp4'
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo','-pix_fmt','rgb24',
               '-s','1280x720','-r','30','-i','-','-an','-c:v','libx264','-preset','veryfast','-threads','2',
               '-crf','16','-pix_fmt','yuv420p','-movflags','+faststart','-n',str(path)]
        count = 0
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as process:
            for j,k,page in frames(source):
                if k in (0,75,149):
                    page.resize((768,432)).save(stage/f'{j}_{k}.jpg',quality=94)
                process.stdin.write(page.tobytes())
                count += 1
            process.stdin.close()
            if process.wait() or count!=len(SHOTS)*COUNT:
                raise ValueError('incomplete video')
        write_once(stage/'receipt.json',dict(source=digest(source/'complete.json'),video=digest(path),
                   frames=count,fps=30,shots=SHOTS,script=digest(Path(__file__))))
        stage.rename(dest)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('name')
    args = parser.parse_args()
    if not args.name.isidentifier() or not args.source.isidentifier():
        parser.error('use local experiment names')
    encode(ROOT/args.source,ROOT/args.name)
