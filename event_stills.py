"""Match authored replay events to actual saved H.264 frame serials.
The stills are complete decoded frames with unchanged credits and no overlay.
"""
from night_report import ROOT,OUT,read,write,export
from flight import Fleet
from PIL import Image
import subprocess,csv,io,numpy as np
from html import escape
from pathlib import Path
import sys

def extract(movie,idx,expected):
    res=subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-threads','1','-ss',f'{idx/30:.8f}',
        '-i',str(movie),'-filter_threads','1','-frames:v','1','-f','image2pipe','-vcodec','png',
        '-compression_level','2','pipe:1'],capture_output=True,check=True)
    assert not res.stderr and list(Image.open(io.BytesIO(res.stdout)).size)==expected
    return res.stdout

def frames(fleet,name):
    with (OUT/(name+'_chapters.csv')).open(encoding='utf-8-sig') as f:chapters=list(csv.DictReader(f))
    count=0
    for chapter in chapters:
        p=(ROOT/chapter['source']).parent
        video=read(p/'film.json')
        t=read(p/'trial.json')
        stamps=np.genfromtxt(p/'timestamps.csv',delimiter=',',names=True)
        assert video['output_fps']==30 and int(chapter['frames'])==video['frames']
        assert abs(float(chapter['start_s'])*30-count)<.01
        times=dict(zip(stamps['serial'],stamps['scene_s']))
        actor=t['actor']
        event='liftoff' if p.name.endswith('_departure') else 'touchdown'
        center=fleet.event(actor,event)
        period=fleet.info[actor]['period']
        center+=round((np.median(stamps['scene_s'])-center)/period)*period
        samples=np.array([times[s] for s in video['serials']])
        assert samples.min()<center<samples.max() and np.all(np.diff(samples)>=0)
        i=int(np.argmin(abs(samples-center)))
        assert abs(samples[i]-center)<.12
        serial=video['serials'][i]
        tag=f'{name}_{actor}_{event}.png'
        dest=OUT/'Events'/tag
        master=OUT/(name+'.mp4')
        if not dest.exists() or dest.stat().st_mtime_ns<master.stat().st_mtime_ns:
            data=extract(master,count+i,video['size'])
            assert data==extract(p/'Live.mp4',i,video['size'])
            tmp=dest.with_suffix('.tmp')
            tmp.write_bytes(data)
            tmp.replace(dest)
        yield dict(movie=name+'.mp4',frame=count+i,video_s=round((count+i)/30,6),
            actor=actor,event=event,serial=serial,event_s=round(center,6),replay_s=round(float(samples[i]),6),
            offset_ms=round(1000*float(samples[i]-center),3),fov=t['lenses']['cam0']['fov'],
            still='Events/'+tag,source=chapter['source'],fps=chapter['fps'],label=chapter['title'])
        count+=video['frames']

def build():
    (OUT/'Events').mkdir(exist_ok=True)
    fleet=Fleet()
    groups=[]
    rows=[]
    for key,label in [('Rotation','Liftoff'),('Touchdown','Touchdown'),('RunwayPair','Paired cameras'),('Conditions','Weather')]:
        if not (OUT/(key+'_chapters.csv')).exists():continue
        take=list(frames(fleet,key))
        assert len(take)==(10 if key=='RunwayPair' else 5)
        rows.extend(take)
        links=[]
        for r in take:
            text=escape(r['label'])
            links.append(f"""<figure><a href="{r['still']}"><img src="{r['still']}" alt="{text}" loading="lazy"></a>
                <figcaption><b>{text}</b><br>{r['fov']:g}° main · {r['fps']} fps · {r['offset_ms']:+.1f} ms
                <br><a href="{r['movie']}#t={max(0,r['video_s']-2):.3f},{r['video_s']+2:.3f}">Watch 4 seconds</a>
                &nbsp; <a href="../{r['source']}">Full take</a></figcaption></figure>""")
        groups.append(f'<h2><a href="{key}.mp4">{label}</a></h2><section>{"".join(links)}</section>')
    assert len({r['still'] for r in rows})==len(rows)
    export('event_frames.csv',rows)
    offsets=np.abs([r['offset_ms'] for r in rows])
    print(len(rows),'exact decoded frames. Absolute event offset, median/max ms',np.median(offsets),max(offsets))
    write(OUT/'Events.html',f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Runway events · KDAB</title>
    <style>body{{background:#0a141c;color:#d4e1e6;margin:4vw;font:16px/1.5 system-ui}}a{{color:#86e2d1}}
    h1,h2,b{{color:white}}p{{max-width:82ch}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,500px),1fr));gap:24px}}
    figure{{margin:0}}img{{display:block;width:100%;margin-bottom:10px}}h2{{margin-top:2em;border-top:1px solid #40525e;padding-top:.6em}}</style>
    <a href="index.html">All comparisons</a> &nbsp; <a href="event_frames.csv">Frame times and serials</a>
    <h1>KDAB · Runway events</h1>
    <p>Simulated views from the MicaPlex mast. Each still is the saved video frame closest to the scheduled liftoff or touchdown.
    Positive offsets are after the event. The largest absolute difference was {max(offsets):.1f} ms. Frame rates measure live capture.
    The movies play at 30 fps.</p><p>Open a still to see the full frame and credits. Aircraft names come from the simulation.</p>
    {''.join(groups)}</html>""")
if __name__=='__main__':build()
