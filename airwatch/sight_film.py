"""A replay illustrating conditional optical disagreement during a contested match."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
from PIL import Image,ImageDraw

from . import sight_pass
from .block_film import review
from .check_archive import METRICS,rows
from .check_historical import audit as verify_history
from .check_sight import audit as verify_sight
from .evidence_film import BG,PANEL,LINE,WHITE,TEAL,GOLD,BLUE,MUTED,text,corners
from .recordings import read
from .reserve_protocol import digest,write_once


def graph(draw,trace):
    text(draw,32,852,'All measured directions',23,WHITE,bold=True)
    text(draw,356,852,'Conditional interval',21,BLUE)
    text(draw,958,852,'Simulated shift    25 m',21,GOLD)
    def xy(t,v):
        return round(91+74*t),round(1015-v*1.32)
    for v in (0,25,50,100):
        y = xy(0,v)[1]
        text(draw,77,y,str(v)+' m',17,MUTED,right=True)
        draw.line((91,y,1275,y),LINE,2)
    for t in (0,4,7,10,13,16):
        text(draw,xy(t,0)[0]-10,1046,str(t)+' s',17,MUTED)
    q = [a for a in trace if a['interval']]
    if not q:
        return
    for a,b in zip(q,q[1:]):
        x,y = (r['interval'].get('transverse_m') for r in (a,b))
        if x and y:
            draw.polygon([xy(a['t'],x[0]),xy(b['t'],y[0]),xy(b['t'],y[1]),xy(a['t'],x[1])],'#243e5b')
            for j in range(2):
                draw.line((*xy(a['t'],x[j]),*xy(b['t'],y[j])),BLUE,3)
    draw.line((*xy(7,25),*xy(q[-1]['t'],25)),GOLD,3)
    draw.line((*xy(q[-1]['t'],0),*xy(q[-1]['t'],100)),WHITE,2)


def render(raw,frame,trace,i,credit):
    shot = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(shot)
    text(d,32,44,'KDAB',30,TEAL,bold=True)
    text(d,155,44,'When the report moves toward another aircraft',32,WHITE,bold=True)
    text(d,1886,44,'HEAVY RAIN    /    SYNTHETIC CAMERA    /    30 FPS',21,MUTED,right=True)
    # A fixed editorial pan. No report or recognition output steers the crop.
    left = max(0,round(605-1.34*max(0,i-130)-.0027*max(0,i-235)**2))
    sky = raw.crop((left,237,left+640,597)).resize((1280,720),Image.Resampling.LANCZOS)
    shot.paste(sky,(32,87))
    last = trace[-1]
    def xy(p):
        return round(32+2*(p[0]-left)),round(87+2*(p[1]-237))
    for o in frame['observations']:
        if o['track']==last['track']:
            x,y = xy(o['center_px'])
            corners(d,x,y,o['width_px']+12,o['height_px']+12,TEAL)
    x,y = xy(last['xy'])
    points = [(x-14,y),(x,y-14),(x+14,y),(x,y+14),(x-14,y)]
    d.line(points,BG,8)
    d.line(points,GOLD,4)
    d.rectangle((49,106,425,151),BG)
    text(d,64,129,f'MicaPlex   /   2× crop    {i/30:05.2f} s',22,WHITE,bold=True)
    d.rectangle((32,766,490,806),BG)
    text(d,50,786,credit,17,WHITE)
    d.rectangle((1336,87,1888,1054),PANEL)
    x = 1360
    text(d,x,122,'ORIGINAL FIELD OF VIEW',18,MUTED,bold=True)
    shot.paste(raw.resize((504,284),Image.Resampling.LANCZOS),(x,150))
    a = x+round(left*504/1280)
    d.rectangle((a,243,a+252,385),outline=WHITE,width=2)
    text(d,x,469,'[  ]   Optical track',20,TEAL,bold=True)
    d.line([(x+243,469),(x+252,460),(x+261,469),(x+252,478),(x+243,469)],GOLD,3)
    text(d,x+275,469,'Position report',20,GOLD,bold=True)
    d.line((x,504,1864,504),LINE,2)
    text(d,x,541,'SIMULATED REPORT',18,MUTED,bold=True)
    text(d,x,584,'25 m left' if i>=210 else 'Shift starts at 7 s',33,GOLD if i>=210 else WHITE,bold=True)
    text(d,x,635,'Ordinary link',20,MUTED)
    text(d,1863,635,{'competing':'Contested','unique':'Matched','none':'Unavailable',
         'history_only':'Prior match only'}[last['support']],21,WHITE,right=True,bold=True)
    d.line((x,674,1864,674),LINE,2)
    text(d,x,711,'WITHOUT AN IDENTITY MATCH',18,BLUE,bold=True)
    band = (last['interval'] or {}).get('transverse_m')
    text(d,x,755,'Awaiting comparison' if not band else f'{band[0]:.1f} to {band[1]:.1f} m',30,WHITE,bold=True)
    text(d,x,798,'Assumes a visible target and synced clocks.',19,MUTED)
    d.line((x,833,1864,833),LINE,2)
    text(d,x,873,'USING THE EARLIER LINK',18,TEAL,bold=True)
    first = next((v for v in trace if v['historical']),None)
    if first:
        u,v = first['vector']
        text(d,x,918,f'{abs(u):.1f} m left, {abs(v):.1f} m down',29,WHITE,bold=True)
        text(d,x,965,f'First response after {first["t"]-7:.2f} s',21,MUTED)
        text(d,x,1006,'Identity remains provisional',21,TEAL,bold=True)
    else:
        text(d,x,918,'No indication yet',29,WHITE,bold=True)
        text(d,x,965,'A competing fit pauses the ordinary',20,MUTED)
        text(d,x,996,'comparison. The earlier link is separate.',20,MUTED)
    graph(d,trace)
    return shot


def chart():
    verify_sight(METRICS/'sight_906')
    verify_history(METRICS/'historical_900')
    data = rows(METRICS/'sight_906'/'summary.csv')
    def count(rule,case,key):
        return sum(int(r[key]) for r in data if r['scope']=='all' and r['rule']==rule and r['case']==case)
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    text(d,86,80,'KDAB    /    UNASSIGNED OPTICAL CHECK',27,TEAL,bold=True)
    text(d,1834,80,'SYNTHETIC REPLAY    /    SIGHT 906',24,MUTED,right=True)
    text(d,86,189,'How much does clock uncertainty cost?',63,WHITE,bold=True)
    text(d,86,276,'Three consecutive reports disagree with every measured direction. No identity is assigned.',32,MUTED)
    text(d,86,353,'ASSUMPTIONS',22,MUTED,bold=True)
    for x,label in [(683,'25 m lateral'),(1110,'50 m lateral'),(1539,'Unchanged')]:
        text(d,x,353,label,26,WHITE,bold=True)
    for i,(rule,label) in enumerate([('synchronized','12 m   /   synced'),
                                      ('wide_synchronized','24 m   /   synced'),('wide','24 m   /   ±250 ms')]):
        y = 451+i*151
        d.line((86,y-60,1834,y-60),LINE,2)
        text(d,86,y+7,label,33,WHITE,bold=True)
        for x,c in [(683,'side25'),(1110,'side50'),(1539,'noisy')]:
            total = count(rule,c,'stations')
            first = count(rule,c,'first')
            valid = count(rule,c,'first_valid')
            if total!=1728:
                raise ValueError('changed denominator')
            text(d,x,y-7,f'{first:,}',36,WHITE,bold=True)
            text(d,x+145,y-7,f'{valid:,}',36,TEAL,bold=True)
            d.rectangle((x,y+31,x+265,y+47),LINE)
            for n,color in [(first,WHITE),(valid,TEAL)]:
                if n:
                    d.rectangle((x,y+31,x+round(n*265/total),y+47),color)
    text(d,86,898,'White counts all indications.',29,WHITE,bold=True)
    text(d,594,898,'Green counts those whose assumptions held in simulation.',29,TEAL,bold=True)
    text(d,86,976,'1,728 trials per cell   /   24 reused clips × 12 report draws × 6 error settings   /   Visibility is assumed.',27,MUTED)
    return page


def pictures(rec,frames,trace):
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    source = rec.frames(decoder_threads=1)
    try:
        for i in range(480):
            j,raw = next(source)
            if j!=i or abs(rec.scene[i]-frames[i]['t'])>1.e-6:
                raise ValueError('capture mismatch')
            if i>=60:
                observed = [x for x in trace if x['frame']<=i]
                frame = Image.fromarray(cv2.cvtColor(rec.crop(raw),cv2.COLOR_BGR2RGB))
                yield render(frame,frames[i],observed,i,credit)
    finally:
        source.close()


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    rec,frames,trace = sight_pass.verified(root)
    card = chart()
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'film'
        dest.mkdir()
        path = dest/'KDAB_Optical_Disagreement.mp4'
        cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1920x1080','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for page in pictures(rec,frames,trace):
                proc.stdin.write(page.tobytes())
            frozen = card.tobytes()
            for _ in range(300):
                proc.stdin.write(frozen)
            proc.stdin.close()
            if proc.wait():
                raise ValueError('encoding failed')
        review(path).save(dest/'review.jpg',quality=95)
        card.save(dest/'results.png')
        write_once(dest/'timeline.json',trace)
        write_once(dest/'receipt.json',dict(code=digest(Path(__file__)),trace=digest(Path(sight_pass.__file__)),
                   capture=digest(rec.path/'Live.mp4'),spec=sight_pass.SPEC,case=sight_pass.CASE,
                   archives={k:digest(METRICS/k/'manifest.json') for k in ('block_891','historical_900','sight_906')},
                   frames=720,fps=30,files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    encode(args.root,args.out)
