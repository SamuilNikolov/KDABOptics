"""Render a local review film from saved estimates. Preserve every source credit row."""
import argparse
import csv
import subprocess
import cv2
import numpy as np

from .challenge import reference,replay
from .recordings import WORK, STORE, Recording, read

INK = (29,22,14)
PALE = (236,237,223)
MINT = (190,235,91)
GOLD = (102,193,255)


def text(frame,msg,xy,scale=.55,color=PALE,thickness=1):
    cv2.putText(frame,msg,xy,cv2.FONT_HERSHEY_SIMPLEX,scale,color,thickness,cv2.LINE_AA)


def draw(image,t,obs,links,reference_type):
    page = cv2.copyMakeBorder(image,78,104,0,0,cv2.BORDER_CONSTANT,value=INK)
    text(page,'KDAB    /    MICAPLEX', (24,34),.68,MINT,2)
    text(page,'SIMULATED ROOFTOP    +    BINARY SHAPE CLASSIFIER', (24,60),.49)
    text(page,'REFERENCE   '+reference_type,(980,33),.6,PALE,2)
    text(page,'REPLAY   %05.2f s'%t,(980,58),.5)
    linked = None
    for o,link in zip(obs,links):
        if link['report_id']:
            linked = o,link
        x,y = np.int32(o['center_px'])
        y+=78
        w,h = int(o['width_px']*.56)+4,int(o['height_px']*.62)+5
        color = MINT if o['model'] else GOLD
        for sx in (-1,1):
            for sy in (-1,1):
                px,py = x+sx*w,y+sy*h
                for c,size in [((27,25,19),4),(color,2)]:
                    cv2.line(page,(px,py),(px-sx*11,py),c,size,cv2.LINE_AA)
                    cv2.line(page,(px,py),(px,py-sy*9),c,size,cv2.LINE_AA)
        tag = '#%02d  '%o['track']+(o['model'] or ('JET' if o['family']=='narrowbody_jet' else 'UNRESOLVED'))
        xx,yy = min(max(x-w,4),1088),max(110,y-h-9)
        cv2.rectangle(page,(xx,yy-22),(xx+cv2.getTextSize(tag,0,.52,1)[0][0]+16,yy+4),INK,-1)
        text(page,tag,(xx+8,yy-4),.52,color)
        px,py = np.rint(o['anchor_px']).astype(int)
        cv2.drawMarker(page,(px,py+78),MINT,cv2.MARKER_CROSS,10,1,cv2.LINE_AA)
        if link.get('report_in_view'):
            rx,ry = np.rint(link['report_px']).astype(int)
            cv2.circle(page,(rx,ry+78),6,GOLD,1,cv2.LINE_AA)
    y = page.shape[0]-67
    text(page,'VISUAL TRACK',(25,y),.48,MINT)
    text(page,'LINE OF SIGHT',(332,y),.48,MINT)
    text(page,'SIMULATED REPORT',(634,y),.48,GOLD)
    text(page,'ASSUMED CENTERLINE',(951,y),.48,PALE)
    if linked:
        o,link=linked
        m=o['metric']
        text(page,o['model'] or 'Type unresolved',(25,y+39),.75,PALE,2)
        text(page,'%.2f / %+.2f deg'%(o['azimuth_deg'],o['elevation_deg']),(332,y+39),.6)
        text(page,'%.4f deg apart'%link['angle_deg'],(634,y+39),.6)
        text(page,('%.0f m range'%m['range_m']) if m else 'Bearing only',(951,y+39),.6)
    else:
        text(page,'Waiting for association',(25,y+39),.6,GOLD)
    return page


def make(folder):
    with (folder/'summary.csv').open(encoding='utf8') as f:
        clips = [r for r in csv.DictReader(f) if r['clip'].startswith('M6_')]
    if len(clips)!=5:
        raise ValueError('expected all five M6 trials')
    clips.sort(key=lambda r:['C172P','DA42','DA62','A320neo','B739'].index(r['actor']))
    cmd = ['ffmpeg','-nostdin','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24',
           '-s','1280x960','-r','30','-i','-','-an','-c:v','libx264','-threads','3','-crf','16',
           '-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(folder/'optical.mp4')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as job:
        for item in clips:
            rec = Recording(STORE/item['clip'])
            preds = read(folder/(item['clip'].replace('/','_')+'.json'))
            rows = {i:(t,obs,links) for i,t,obs,links in replay(rec,preds,reference(rec,'nominal'))}
            for i,image in rec.frames():
                if i<90:
                    continue
                if i>=270:
                    break
                if i not in rows or image.shape!=(778,1280,3) or rec.fps!=30:
                    raise ValueError('review requires stride 1 and native M6 films')
                page = draw(image,*rows[i],item['actor'])
                job.stdin.write(page.tobytes())
                if i==150:
                    cv2.imencode('.jpg',page,[cv2.IMWRITE_JPEG_QUALITY,94])[1].tofile(folder/(item['actor']+'.jpg'))
        job.stdin.close()
        if job.wait():
            raise RuntimeError('video encoding failed')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',default='checked')
    args = parser.parse_args()
    make(WORK/args.name)
