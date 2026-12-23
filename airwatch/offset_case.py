"""Repeat a chosen KDAB pass with an independently shifted simulated position feed."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image,ImageDraw

from sitegeo import llh,enu
from .integrity import Feed,stream
from .integrity_study import axes
from .mount_demo import text,WHITE,GREEN,AMBER,MUTED,RED,BG
from .recordings import STORE,Recording,read,MODELS
from .reserve_protocol import DEST,digest,write_once,identifier
from .reserve_run import verified
from .score import table


def prepare(folder,group,phase,actor):
    name = f'WX_Reserve{group}_{phase}_{actor}.json'
    path = folder/name
    if digest(path)!=read(folder/'manifest.json')['clips'][name]:
        raise ValueError('changed comparator input')
    data = read(path)
    index = read(DEST/'inputs.json')
    clip, = [k for k,v in index['clips'].items() if (v['actor'],v['group'],v['phase'])==
             (actor,data['group'],phase)]
    rec = Recording(STORE/clip)
    if digest(rec.path/'Live.mp4')!=index['clips'][clip]['files'][clip+'/Live.mp4']:
        raise ValueError('changed capture')
    info = read(DEST/'complete.json')['data']['records'][clip]['analyzer']
    identity = dict(index=identifier(index),clip=clip,arm='analyzer')
    frames,sha = verified(DEST/'observations'/info['file'],identity)
    if sha!=info['sha256'] or identifier(frames)!=data['frames_sha256']:
        raise ValueError('unexpected visual observations')
    return rec,[f for f in frames if f['frame']<480],data


def shifted(packet,delta):
    pos = enu(packet['lon'],packet['lat'],packet['h'])
    x,y,h = llh(pos+delta)
    return dict(packet,lon=float(x),lat=float(y),h=float(h))


def experiment(frames,data,delta,start,stop,sigma):
    packets = []
    feed = Feed()
    schedule = {}
    eye = np.array(data['eye'])
    subject = data['target']
    for i,f in enumerate(data['samples']):
        source, = [p for p in f['reports'] if p['id']==subject]
        bias = delta if start<=i/5<stop else np.zeros(3)
        p = shifted(source,bias)
        feed.add(p)
        packets.append(p)
        schedule[f['t']] = source,bias
    checked = list(stream(frames,feed,trusted_until=frames[0]['t']+start-.1,report_sigma_m=sigma))
    # Ground truth enters the scorer only after the entire comparison.
    rows = {}
    for item in checked:
        t = item['t']
        if t not in schedule:
            continue
        true,bias = schedule[t]
        report = feed.snapshot(t)[subject]
        point = enu(true['lon'],true['lat'],true['h'])
        basis = axes(point,eye)
        match = next((v for v in item['integrity'] if v['report_id']==subject),{})
        measurement = match.get('displacement',{})
        expected = np.array([basis[k]@bias for k in ('right','up')])
        row = dict(frame=item['frame'],time_s=t-frames[0]['t'],t=t,
                   **{'actual_'+k:v for k,v in true.items() if k not in ('id','t')},
                   **{'reported_'+k:v for k,v in zip(('lon','lat','h'),llh(report['enu']))},
                   injected_east_m=bias[0],injected_north_m=bias[1],injected_up_m=bias[2],
                   expected_transverse_m=float(np.linalg.norm(expected)),
                   expected_radial_m=float(basis['radial']@bias),
                   track=match.get('track'),assessment=measurement.get('assessment','no estimate'),
                   attribution=match.get('attribution','unresolved'))
        for k in ('mean_right_m','mean_up_m','mean_transverse_m','min_transverse_m','angle_deg','time_score'):
            row[k] = measurement.get(k)
        if row['mean_right_m'] is not None:
            row['vector_error_m'] = float(np.linalg.norm([row['mean_right_m'],row['mean_up_m']]-expected))
        rows[item['frame']] = row
    return packets,checked,rows


def draw_page(image,row,history,i,credit,case):
    page = Image.new('RGB',(1600,900),BG)
    draw = ImageDraw.Draw(page)
    page.paste(Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB)),(0,90))
    text(draw,28,45,'KDAB    /    MicaPlex',29,GREEN,bold=True)
    text(draw,390,45,case,25,WHITE,bold=True)
    text(draw,1575,45,f'SIMULATION    /    {i/30:05.2f} s',19,MUTED,right=True,bold=True)
    label,color = {'spatial_mismatch':('Spatial mismatch',RED),
                   'timing_ambiguous':('Check timing',AMBER),
                   'no_persistent_transverse_mismatch':('Within tolerance',GREEN),
                   'pending':('Checking',AMBER)}.get(row['assessment'],('Acquiring',MUTED))
    text(draw,1302,127,'OPTICAL CHECK',16,MUTED,bold=True)
    text(draw,1302,168,label,24,color,bold=True)
    text(draw,1302,237,'Injected ENU offset',18,MUTED)
    for j,k in enumerate(('east','north','up')):
        text(draw,1302,278+32*j,k.capitalize(),18,WHITE)
        text(draw,1572,278+32*j,f"{row['injected_'+k+'_m']:+.1f} m",20,AMBER,right=True,bold=True)
    draw.line((1302,377,1570,377),'#304859',2)
    text(draw,1302,414,'Across the sightline',20,WHITE,bold=True)
    for j,(key,title,c) in enumerate([('expected_transverse_m','Expected',AMBER),
                                     ('mean_transverse_m','Measured',GREEN)]):
        text(draw,1302,458+35*j,title,18,MUTED)
        value = row[key]
        text(draw,1572,458+35*j,'—' if value is None else f'{value:.1f} m',20,c,right=True,bold=True)
    peak = max(10,max(r['expected_transverse_m'] for r in history)*1.25,
               max(r['mean_transverse_m'] or 0 for r in history)*1.15)
    for y in (545,600,655):
        draw.line((1302,y,1570,y),'#304859',1)
    for key,c in [('expected_transverse_m',AMBER),('mean_transverse_m',GREEN)]:
        last = None
        for entry in history:
            value = entry[key]
            p = (1302+int(268*entry['frame']/480),655-int(110*value/peak)) if value is not None else None
            if p and last:
                draw.line((last,p),c,3)
            last = p
    text(draw,1302,707,'Two-second mean',17,MUTED)
    text(draw,1302,741,'Timing allowance ±250 ms',17,MUTED)
    text(draw,27,853,'Camera bearing',19,GREEN,bold=True)
    text(draw,250,853,'Reported position',19,AMBER,bold=True)
    text(draw,561,853,'5 Hz simulated feed    /    30 fps video',18,WHITE)
    text(draw,1576,853,credit,16,MUTED,right=True)
    draw.rectangle((0,896,round(1599*(i+1)/480),899),fill=GREEN)
    return page


def encode(rec,checked,rows,work,case):
    video = work/'KDAB_Offset.mp4'
    command = ['ffmpeg','-nostdin','-loglevel','error','-filter_threads','1','-f','rawvideo',
               '-pix_fmt','rgb24','-s','1600x900','-r','30','-i','-','-an','-c:v','libx264',
               '-preset','veryfast','-threads','2','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',
               '-n',str(video)]
    lookup = {f['frame']:f for f in checked}
    credit = read(rec.path/'trial.json')['maps'].replace('\ufffd','·')
    history = []
    count = 0
    cv2.setNumThreads(1)
    with subprocess.Popen(command,stdin=subprocess.PIPE) as proc:
        for i,frame in rec.frames(decoder_threads=1):
            if i>=480:
                break
            if i in rows:
                row = rows[i]
                history.append(row)
                point = enu(*(row['reported_'+k] for k in ('lon','lat','h')))
                (x,y),visible = rec.lenses[0].project(point)
            if i in lookup:
                obs = lookup[i]['observations']
            page = draw_page(rec.crop(frame),row,history,i,credit,case)
            draw = ImageDraw.Draw(page)
            item = next((o for o in obs if o['track']==row['track']),None)
            if item:
                u,v = item['anchor_px']
                v += 90
                w = item['width_px']*.56
                for a,b in ((1,-1),(-1,-1),(1,1),(-1,1)):
                    z,h = u+a*w,v+b*34
                    shape = [(z-a*18,h),(z,h),(z,h-b*16)]
                    draw.line(shape,BG,6)
                    draw.line(shape,GREEN,3)
                draw.ellipse((u-5,v-5,u+5,v+5),GREEN,outline=BG,width=2)
            if visible:
                v = y+90
                shape = [(x,v-13),(x+13,v),(x,v+13),(x-13,v),(x,v-13)]
                draw.line(shape,BG,7)
                draw.line(shape,AMBER,3)
            if i in (97,230,330,460):
                page.resize((960,540)).save(work/f'{i}.jpg',quality=94)
            proc.stdin.write(page.tobytes())
            count += 1
        proc.stdin.close()
        if proc.wait() or count!=480:
            raise ValueError('incomplete video')


def run(args):
    if args.out.exists() or not 1<=args.start<args.stop<=16 or not np.isfinite(args.enu).all():
        raise ValueError('use new folder and a finite offset in a 1 to 16 s interval')
    rec,frames,data = prepare(args.inputs,args.weather,args.phase,args.actor)
    packets,results,rows = experiment(frames,data,np.asarray(args.enu),args.start,args.stop,args.sigma)
    with TemporaryDirectory(dir=args.out.parent) as temp:
        dest = Path(temp)/'case'
        dest.mkdir()
        table(dest/'score.csv',list(rows.values()))
        for name,records in [('frames',frames),('reports',packets),('checks',results)]:
            with (dest/(name+'.jsonl')).open('w',encoding='utf8') as f:
                for r in records:
                    print(json.dumps(r,allow_nan=False),file=f)
        if args.video:
            encode(rec,results,rows,dest,f'{args.actor}    /    {args.phase.capitalize()}    /    {args.weather} weather')
        write_once(dest/'receipt.json',dict(actor=args.actor,phase=args.phase,weather=args.weather,
                   delta_enu_m=args.enu,start=args.start,stop=args.stop,sigma=args.sigma,
                   trusted_until=frames[0]['t']+args.start-.1,
                   files={p.name:digest(p) for p in dest.iterdir()}))
        dest.rename(args.out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('inputs',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--actor',choices=MODELS,default='A320neo')
    p.add_argument('--phase',choices=('departure','landing'),default='departure')
    p.add_argument('--weather',choices=('Light','Squall'),default='Squall')
    p.add_argument('--enu',type=float,nargs=3,default=[0.,25.,10.])
    p.add_argument('--start',type=float,default=4.)
    p.add_argument('--stop',type=float,default=12.)
    p.add_argument('--sigma',type=float,default=3.,help='assumed report noise in the checker')
    p.add_argument('--video',action='store_true')
    run(p.parse_args())
