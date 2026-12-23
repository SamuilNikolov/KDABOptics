"""Encode an annotated comparison using existing frozen image-only predictions."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image,ImageDraw

from sitegeo import llh
from .integrity import Feed,stream
from .integrity_study import aligned,axes
from .mount_demo import text,WHITE,GREEN,RED,AMBER,MUTED,BG
from .recordings import STORE,Recording,read
from .reserve_protocol import DEST,digest,write_once
from .reserve_run import verified

CLIP = 'WX_ReserveLight_departure/03_C172P_departure'
PAIR = ('S01','S03')
W,H = 1600,900


def prepare(root):
    meta = read(root/'manifest.json')
    name = 'WX_ReserveLight_departure_C172P.json'
    if digest(root/name)!=meta['clips'][name]:
        raise ValueError('unexpected input')
    samples = read(root/name)
    receipt = read(DEST/'complete.json')['data']
    info = receipt['records'][CLIP]['analyzer']
    identity = dict(index=receipt['index'],clip=CLIP,arm='analyzer')
    frames,sha = verified(DEST/'observations'/info['file'],identity)
    if sha!=info['sha256']:
        raise ValueError('unexpected optical record')
    rec = Recording(STORE/CLIP)
    if digest(rec.path/'Live.mp4')!=read(DEST/'inputs.json')['clips'][CLIP]['files'][CLIP+'/Live.mp4']:
        raise ValueError('unexpected recording')
    feed = Feed()
    packets = []
    for i,(f,base) in enumerate(zip(samples['samples'],aligned(samples),strict=True)):
        rows = {p['id']:p.copy() for p in f['reports']}
        if 15<=i<35:
            offset = 15.*axes(base['S01']['enu'],np.asarray(samples['eye']))['right']
            for k in PAIR:
                x,y,z = llh(base[k]['enu']+offset)
                rows[k].update(lon=float(x),lat=float(y),h=float(z))
        elif 40<=i<60:
            rows['S01']['id'],rows['S03']['id'] = 'S03','S01'
        elif i>=65:
            rows['S01'] = dict(id='S01',position_valid=False,t=f['t'])
        for row in rows.values():
            packets.append(row)
            feed.add(row)
    frames = [f for f in frames if f['frame']<480]
    output = list(stream(frames,feed,sorted(feed.stamps),frames[0]['t']+2.8))
    return rec,frames,packets,feed,output,samples['samples']


def render(sensor,frame,info,links,scene,cohort,phase,credit):
    page = Image.new('RGB',(W,H),BG)
    draw = ImageDraw.Draw(page)
    page.paste(Image.fromarray(cv2.cvtColor(sensor,cv2.COLOR_BGR2RGB)),(0,90))
    text(draw,30,44,'KDAB     /     MicaPlex',29,GREEN,bold=True)
    text(draw,390,44,'Optical tracks and simulated ADS-B',27,WHITE,bold=True)
    text(draw,1568,44,f"SIMULATION      /      {frame/30:05.2f} s",20,MUTED,right=True,bold=True)
    for o in info['observations']:
        if o['track'] not in (1,2):
            continue
        x,y = o['anchor_px']
        y += 90
        r = max(20,o['width_px']*.58)
        for a,b in ((-1,-1),(-1,1),(1,1),(1,-1)):
            u,v = x+a*r,y+b*22
            corners = [(u-a*11,v),(u,v),(u,v-b*9)]
            draw.line(corners,BG,6)
            draw.line(corners,GREEN,3)
        tag = 'T'+str(o['track'])
        draw.rounded_rectangle((x-20,y-53,x+20,y-28),4,BG)
        text(draw,x-12,y-41,tag,16,GREEN,bold=True)
    for k,(x,y) in links.items():
        y += 90
        shape = [(x,y-10),(x+10,y),(x,y+10),(x-10,y),(x,y-10)]
        draw.line(shape,BG,6)
        draw.line(shape,AMBER,3)
        draw.rounded_rectangle((x-24,y+14,x+24,y+39),4,BG)
        text(draw,x-15,y+26,k,16,AMBER,bold=True)
    text(draw,1306,129,'EVIDENCE',17,MUTED,bold=True)
    status = cohort.get('status')
    crossed = scene.get('status')=='identity_conflict'
    bad = status=='set_mismatch'
    gap = info['report_health'].get('S01')=='position_unavailable'
    result = ('Position unavailable' if gap else 'Identity conflict' if crossed else
              'Spatial mismatch' if bad else 'Checking residuals' if status=='pending' else
              'Geometry fits' if status=='set_compatible' else 'Acquiring tracks')
    text(draw,1306,171,result,24,RED if bad or crossed else AMBER if gap else WHITE,bold=True)
    text(draw,1306,231,'Best group fit',19,MUTED)
    value = cohort.get('best_worst_m')
    text(draw,1306,277,'—' if value is None or gap else f'{value:.1f} m',37,WHITE,bold=True)
    text(draw,1306,324,'Worst ray distance after',17,MUTED)
    text(draw,1306,349,'trying every assignment',17,MUTED)
    draw.line((1306,390,1570,390),'#365060',2)
    text(draw,1306,428,'PRIOR ID MATCH',17,MUTED,bold=True)
    v = scene.get('history_worst_deg')
    text(draw,1306,469,'—' if v is None or gap else f'{v:.3f}°',30,WHITE,bold=True)
    text(draw,1306,517,'Largest bearing error',17,MUTED)
    draw.line((1306,558,1570,558),'#365060',2)
    text(draw,1306,597,'TEST INPUT',17,MUTED,bold=True)
    title = ('Both shifted 15 m' if 15<=phase<35 else 'IDs exchanged' if 40<=phase<60 else
             'S01 loses its fix' if phase>=65 else 'Original reports')
    text(draw,1306,644,title,23,AMBER,bold=True)
    text(draw,1306,731,'Reports at 5 Hz',18,MUTED)
    text(draw,1306,760,'Camera at 30 fps',18,MUTED)
    text(draw,30,853,'T   Camera track',19,GREEN,bold=True)
    text(draw,249,853,'S   Reported position',19,AMBER,bold=True)
    text(draw,595,853,'Research replay    /    Cause unknown',18,WHITE)
    text(draw,1569,853,credit,16,MUTED,right=True)
    draw.rectangle((0,896,round(1599*(frame+1)/480),899),fill=GREEN)
    return page


def encode(root,dest):
    if dest.exists():
        raise FileExistsError(dest)
    rec,frames,packets,feed,output,samples = prepare(root)
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    with TemporaryDirectory(dir=dest.parent) as tmp:
        work = Path(tmp)/'demo'
        work.mkdir()
        video = work/'KDAB_Integrity.mp4'
        for name,rows in [('frames',frames),('reports',packets),('results',output)]:
            with (work/(name+'.jsonl')).open('w',encoding='utf8') as f:
                for row in rows:
                    print(json.dumps(row,allow_nan=False),file=f)
        command = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
                   '-pix_fmt','rgb24','-s',f'{W}x{H}','-r','30','-i','-','-an','-c:v','libx264',
                   '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
                   '-n',str(video)]
        updates = {f['frame']:f for f in output}
        scene,cohort,links = {},{},{}
        cv2.setNumThreads(1)
        with subprocess.Popen(command,stdin=subprocess.PIPE) as proc:
            for i,frame in rec.frames(decoder_threads=1):
                if i>=480:
                    break
                if i in updates:
                    info = updates[i]
                    if info['scene_check']['status']!='awaiting_coherent_reports':
                        scene = info['scene_check']
                    if info['cohort_check']['status']!='awaiting_cohort':
                        cohort = info['cohort_check']
                    phase = int(np.searchsorted([s['t'] for s in samples],info['t'],side='right'))-1
                    if samples[phase]['t']==info['t']:
                        links = {}
                        for k,p in feed.snapshot(info['t']).items():
                            xy,valid = rec.lenses[0].project(p['enu'])
                            if valid and k in PAIR:
                                links[k] = xy
                page = render(rec.crop(frame),i,info,links,scene,cohort,phase,credit)
                if i in (70,130,172,311,440):
                    page.resize((960,540)).save(work/f'{i}.jpg',quality=94)
                proc.stdin.write(page.tobytes())
            proc.stdin.close()
            if proc.wait() or i<479:
                raise ValueError('incomplete comparison')
        write_once(work/'receipt.json',dict(video=digest(video),source=CLIP,frames=480,
                   trusted_until=frames[0]['t']+2.8,code=digest(Path(__file__))))
        work.rename(dest)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    encode(args.inputs,args.output)
