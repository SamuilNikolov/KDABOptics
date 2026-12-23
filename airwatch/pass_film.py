"""Cut two simulated examples and a measured comparison into a 26-second local update."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
from PIL import Image, ImageDraw

from .check_pass import METRICS, read, rows, verify
from .evidence_film import BG, GOLD, LINE, MUTED, TEAL, WHITE, text
from .reserve_protocol import digest, write_once

CUTS = (('Evidence865','KDAB_Optical_Check.mp4',2),('Radial883','KDAB_DA42_Radial.mp4',5))
ARMS = (('peak','nominal','0','Peak   /   nominal'),
        ('joint5','nominal','0','Joint5   /   nominal'),
        ('joint5','nominal','200','Joint5   /   200 ms lag'),
        ('joint5','quick','0','Joint5   /   fast noise'))


def results():
    verify()
    selected = {(r['method'],r['profile'],r['delay_ms'],r['family']):
                (int(r['prompt_accurate']),int(r['stations']))
                for r in rows(METRICS/'pass_878/summary.csv')
                if r['axis']=='lateral' and r['size']=='25'}
    return [[selected[m,p,t,f] for f in ('circuit','maneuver')] for m,p,t,_ in ARMS]


def chart(counts):
    page = Image.new('RGB',(1920,1080),BG)
    d = ImageDraw.Draw(page)
    text(d,90,83,'KDAB    /    PROSPECTIVE SIMULATION',28,TEAL,bold=True)
    text(d,1830,83,'PASS 878     /     ANALYTICAL TRACKS',26,MUTED,right=True)
    text(d,90,188,'How often did we measure a 25 m lateral shift?',63,WHITE,bold=True)
    text(d,90,273,'Success requires the correct direction and at most 5 m of transverse error within 2 seconds.',34,WHITE)
    for x,label in ((90,'METHOD   /   CONDITION'),(635,'CIRCUITS     /     320 TRIALS'),(1260,'MANEUVERS     /     360 TRIALS')):
        text(d,x,388,label,24,MUTED,bold=True)
    for i,((_,_,_,title),pair) in enumerate(zip(ARMS,counts,strict=True)):
        y = 483+i*116
        color = (MUTED,TEAL,GOLD,GOLD)[i]
        text(d,90,y,title,37,WHITE,bold=True)
        for x,(hits,total) in zip((635,1260),pair,strict=True):
            d.rectangle((x,y-16,x+350,y+16),LINE)
            d.rectangle((x,y-16,x+round(350*hits/total),y+16),color)
            text(d,x+394,y,f'{hits/total:.1%}',37,color,bold=True)
    d.line((90,914,1830,914),LINE,2)
    text(d,90,970,'These trials assume uninterrupted tracking. The two camera clips are separate examples.',31,WHITE)
    text(d,90,1022,'A shift directly along the viewing ray can leave the aircraft at the same pixel.',30,MUTED)
    return page


def encode(root,out):
    if out.exists():
        raise FileExistsError(out)
    cv2.setNumThreads(1)
    counts = results()
    cmd = ['ffmpeg','-nostdin','-loglevel','error','-filter_complex_threads','1']
    sources = {}
    for folder,filename,start in CUTS:
        path = root/folder/filename
        receipt = read(path.parent/'receipt.json')
        sources[filename] = digest(path)
        if receipt['files'][filename]!=sources[filename] or (receipt['fps'],receipt['frames'])!=(30,480):
            raise ValueError('changed example')
        cmd.extend(['-threads','1','-ss',str(start),'-t','8','-i',str(path)])
    with TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp)/'film'
        folder.mkdir()
        card = folder/'results.png'
        chart(counts).save(card)
        movie = folder/'KDAB_Integrity_Update.mp4'
        filters = ''.join(f'[{i}:v]fps=30,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}];'
                          for i in range(3))+'[v0][v1][v2]concat=n=3:v=1:a=0[out]'
        subprocess.run(cmd+['-loop','1','-framerate','30','-t','10','-i',str(card),
                            '-filter_complex',filters,'-map','[out]','-an','-r','30','-c:v','libx264',
                            '-preset','veryfast','-threads','2','-crf','16','-movflags','+faststart',
                            '-n',str(movie)],check=True)
        cap = cv2.VideoCapture(str(movie),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
        try:
            if abs(cap.get(cv2.CAP_PROP_FPS)-30)>1.e-6:
                raise ValueError(f'invalid frame rate {cap.get(cv2.CAP_PROP_FPS)}')
            sheet = Image.new('RGB',(1280,1080))
            samples = (5,192,245,455,480,779)
            for i in range(780):
                ok,bgr = cap.read()
                if not ok or bgr.shape!=(1080,1920,3):
                    raise ValueError(f'bad frame {i}')
                if i in samples:
                    n = samples.index(i)
                    thumb = cv2.resize(bgr,(640,360),interpolation=cv2.INTER_AREA)
                    sheet.paste(Image.fromarray(cv2.cvtColor(thumb,cv2.COLOR_BGR2RGB)),(640*(n%2),360*(n//2)))
            if cap.read()[0]:
                raise ValueError('extra frames')
            sheet.save(folder/'review.jpg',quality=94)
        finally:
            cap.release()
        write_once(folder/'receipt.json',dict(sources=sources,cuts=CUTS,counts=counts,
                   frames=780,fps=30,results=digest(METRICS/'pass_878/manifest.json'),
                   files={p.name:digest(p) for p in folder.iterdir()}))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    encode(args.root,args.out)
