"""Ten seconds of saved development decisions. No telemetry or model invocation."""
import argparse
import csv
import subprocess

import cv2
import numpy as np

from .material_trials import setup,verify
from .recordings import Recording,STORE,WORK,read
from .review import INK,PALE,MINT,GOLD,text

ROOT = WORK/'weather'
RED = (109,124,255)


def header(section,title):
    page = np.full((840,1280,3),INK,np.uint8)
    text(page,'KDAB    /    MICAPLEX     +     SIMULATED REPLAY',(24,28),.49,MINT)
    text(page,title,(24,65),.83,PALE,2)
    text(page,'HEAVY RAIN    /    %02d   OF   03'%section,(944,49),.52,PALE)
    return page


def source(rec,start,count):
    for i,im in rec.frames():
        if i<start:
            continue
        if im.shape!=(754,1280,3) or rec.fps!=30:
            raise ValueError('unexpected sensor format')
        yield i,im
        if i==start+count-1:
            return
    raise ValueError('short replay')


def rain(folder,section,clip,first,title):
    rec = Recording(STORE/clip)
    frames = read(folder/(clip.replace('/','_')+'.json'))
    data = {r['frame']:r for r in frames}
    for i,im in source(rec,first,90):
        r = data[i]
        if abs(rec.scene[i]-r['t'])>1e-6:
            raise ValueError('unexpected scene time')
        page = header(section,title)
        page[86:] = im
        canvas = page[86:806]
        for o in r['observations']:
            x,y = np.rint(o['center_px']).astype(int)
            w,h = round(.55*o['width_px'])+5,round(.6*o['height_px'])+6
            color = MINT if o['visual_model'] else GOLD
            for sx in (-1,1):
                for sy in (-1,1):
                    u,v = x+sx*w,y+sy*h
                    for c,n in [(INK,4),(color,2)]:
                        cv2.line(canvas,(u,v),(u-sx*13,v),c,n,cv2.LINE_AA)
                        cv2.line(canvas,(u,v),(u,v-sy*10),c,n,cv2.LINE_AA)
            tag = o['visual_model'] or 'Unresolved'
            u,v = max(0,min(x-w,1090)),max(40,y-h-10)
            cv2.rectangle(canvas,(u,v-34),(u+cv2.getTextSize(tag,0,.72,2)[0][0]+24,v),INK,-1)
            text(canvas,tag,(u+12,v-9),.72,color,2)
        yield page


def labels(folder):
    params = read(folder/'params.json')
    if params.get('edge',1280)!=1280 or not params['stepped'] or params['hz']!=30 or params['clock']!='grid':
        raise ValueError('expected stepped trial')
    with (folder/'ticks.csv').open(encoding='utf8') as f:
        rows = {(r['coat'],int(r['frame'])):r for r in csv.DictReader(f)
                if r['actor']=='DA62' and r['phase']=='departure' and int(r['take'])==params['take']}
    return params['take'],rows


def paint(folder,variant):
    take,rows = labels(folder)
    other,new = labels(variant)
    if take!=other or rows.keys()!=new.keys():
        raise ValueError('expected matched paint recordings')
    coats = ('stock','white')
    records = [Recording(verify(setup('DA62','departure',c,take,True))) for c in coats]
    for pair in zip(*(source(r,12,120) for r in records),strict=True):
        page = header(3,'Same DA62 departure   /   4x crop')
        if len({(i,rows[c,i]['tick']) for c,(i,_) in zip(coats,pair)})!=1:
            raise ValueError('unmatched samples')
        for k,(i,im) in enumerate(pair):
            row = rows[coats[k],i]
            if abs(float(row['scene_s'])-records[k].scene[i])>1e-6:
                raise ValueError('unexpected paint frame')
            y = 86+377*k
            page[y:y+280] = cv2.resize(im[350:420,960:1280],(1280,280))
            page[y+280:y+314] = im[720:]
            text(page,['Stock paint','White paint'][k],(24,y+355),.78,PALE,2)
            for name,x,sample in [('Baseline',400,row),('New model',850,new[coats[k],i])]:
                if sample['tick']!=row['tick'] or sample['scene_s']!=row['scene_s']:
                    raise ValueError('unmatched model times')
                pred = sample['prediction']
                label = pred or ('Withheld' if sample['found']=='True' else 'Missed')
                color = GOLD if not pred else MINT if pred=='DA62' else RED
                text(page,name,(x,y+354),.63,PALE)
                text(page,label,(x+145,y+355),.82,color,2)
        yield page


def make(name,base,stepped,variant):
    folder = ROOT/name
    folder.mkdir(exist_ok=False)
    sources = [rain(ROOT/base,1,'WX_Heavy_departure/01_A320neo_departure',390,'A320neo takeoff'),
               rain(ROOT/base,2,'WX_Heavy_landing/02_DA42_landing',425,'Diamond DA42 landing'),
               paint(ROOT/stepped,ROOT/variant)]
    cmd = ['ffmpeg','-nostdin','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24',
           '-s','1280x840','-r','30','-i','-','-an','-c:v','libx264','-threads','2','-crf','16',
           '-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(folder/'KDAB.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as job:
        for k,src in enumerate(sources):
            for i,page in enumerate(src):
                job.stdin.write(page.tobytes())
                if i==[52,40,48][k]:
                    cv2.imencode('.jpg',page,[cv2.IMWRITE_JPEG_QUALITY,94])[1].tofile(folder/f'view{k+1}.jpg')
        job.stdin.close()
        if job.wait():
            raise RuntimeError('encoder failed')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--base',default='MovingSix811')
    p.add_argument('--stepped',default='MovingSixStep811')
    p.add_argument('--variant',default='TrafficStep811')
    a = p.parse_args()
    if not all(x.isidentifier() for x in vars(a).values()):
        p.error('use local result names')
    cv2.setNumThreads(1)
    make(a.name,a.base,a.stepped,a.variant)
