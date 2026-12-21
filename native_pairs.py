"""Rooftop comparison at native pixel scale with unchanged source cadence.

The first camera is fixed in world space throughout these independent UE runs.
Alignment discards only the heads and tails. No frame resynthesis, resizing,
interpolation, or cropping. All original provider credits stay on both views.
"""
from night_report import ROOT,OUT,inspect,read,write,export
from native_view import optics
from pathlib import Path
from functools import lru_cache
import numpy as np
import subprocess,sys,json
COUNT=300
W,H=2080,1216
PAIRS=[
    ('Lens projection','1024_0','1024_2'),
    ('Wide versus narrow','1024_1','1024_7'),
    ('Fit inside the sensor','1024_4','1024_5'),
    ('Fit to the corners','1024_5','1024_6'),
    ('Sensor shape','1024_8','1024_9'),
    ('Fisheye resolution','768_0','1024_0'),
    ('Rectilinear resolution','768_7','1024_7'),
    ('Sensor noise','1024_0','1024_3')]
def align(a,b,n=COUNT):
    assert len(a)>=n and len(b)>=n
    assert all(np.all(np.diff(t)>=0) for t in (a,b))
    # Begin as soon as both sensors are ready. The airplane leaves the
    # runway-facing sector near the end of these fixed-camera recordings.
    first=max(a[0],b[0])
    # Estimate lag using the whole overlapping record. Keep one fixed
    # integer shift per chapter to preserve the real cadence and all holds.
    candidates=[]
    for lag in range(n-len(a),len(b)-n+1):
        lo=max(0,-lag)
        hi=min(len(a),len(b)-lag)
        ia=lo
        ib=ia+lag
        dt=np.abs(a[ia:ia+n]-b[ib:ib+n])
        candidates.append((np.mean(dt),abs(first-.5*(a[ia]+b[ib])),ia,ib))
    _,_,ia,ib=min(candidates)
    err=1000*np.abs(a[ia:ia+n]-b[ib:ib+n])
    return ia,ib,[round(float(x),3) for x in np.percentile(err,[50,95,100])]

def stamps(p):
    m=read(p/'film.json')
    assert m['output_fps']==30 and m['camera_indices']==[0]
    assert m['frames']==len(m['serials'])
    t=np.genfromtxt(p/'timestamps.csv',delimiter=',',names=True)
    j=np.searchsorted(t['serial'],m['serials'])
    assert np.array_equal(t['serial'][j],m['serials'])
    return t['scene_s'][j]

@lru_cache(None)
def inputs(s):
    p=ROOT/('N3_eye'+s)
    assert read(p/'state.json')['stage']=='complete'
    p=p/'00_B739_ring'
    d=read(p/'trial.json')
    o=optics(d)
    m=read(p/'film.json')
    assert m['size'][0]==o['width'] and m['size'][1]<=H-94
    assert d['progress']>=99.9 and 'Google' in d['maps']
    assert abs(d['stats']['wall_speed']-1)<.02
    c=d['lenses']['cam0']
    label=f"{o['model']} {o['setting_deg']:g}°   /   {o['fit']}   /   {o['width']} × {o['height']}"
    if o['electrons']:label+='   /   Noise on'
    return p,stamps(p),c,label

def filters(a,b,labels,title,n):
    def text(t,x,y,sz,color):
        assert not set(t)&set("':[]%,;")
        return ("drawtext=fontfile='C\\:/Windows/Fonts/segoeuib.ttf':"
            f"text='{t}':x={x}:y={y}:fontsize={sz}:fontcolor={color}")
    parts=[]
    for k,(j,label) in enumerate(zip((a,b),labels)):
        offset=8
        parts.append(f"[{k}:v]trim=start_frame={j}:end_frame={j+n},settb=1/30,setpts=N,"
            f"pad={W//2}:{H}:x=(ow-iw)/2:y=94+trunc((oh-94-ih)/4)*2:color=0x0a141b,"
            +text(label,offset+8,50,24,'white')+f'[v{k}]')
    parts.append('[v0][v1]hstack=inputs=2,'+text('KDAB   /   MicaPlex     •     '+title,16,10,25,'0x8ce0d2')+
        ','+text('737-900ER     /     Native pixels     /     Simulated',W-600,10,22,'0xb8cbd4')+'[v]')
    return ';'.join(parts)

def encode(paths,graph,dest):
    args=['ffmpeg','-nostdin','-y','-loglevel','error','-filter_complex_threads','1']
    for p in paths:args+=['-threads','1','-i',str(p)]
    args+=['-filter_complex',graph,'-map','[v]','-an','-r','30','-fps_mode','cfr','-pix_fmt','yuv420p',
        '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
        '-c:v','libx264','-crf','14','-bf','0','-threads','2','-preset','veryfast',str(dest)]
    subprocess.run(args,check=True,creationflags=subprocess.CREATE_NO_WINDOW)

def assemble():
    rows=[]
    parts=[]
    meta=[';FFMETADATA1','title=KDAB / Roof lens comparisons']
    work=OUT/'LensParts'
    work.mkdir(exist_ok=True)
    for i,(title,a,b) in enumerate(PAIRS):
        p,t,c,left=inputs(a)
        q,u,d,right=inputs(b)
        for key in ('enu','forward','up','right','ev'):
            assert np.allclose(c[key],d[key],atol=1.e-5,rtol=0)
        x,y,ms=align(t,u)
        assert ms[1]<100 and ms[2]<250,(title,ms)
        out=work/f'part{i}.mp4'
        graph=filters(x,y,(left,right),title,COUNT)
        sources=[p/'Live.mp4',q/'Live.mp4']
        args=dict(filters=graph,stamps=[path.stat().st_mtime_ns for path in sources])
        record=out.with_suffix('.json')
        if not out.is_file() or read(record,{})!=args:
            tmp=out.with_suffix('.tmp.mp4')
            encode(sources,graph,tmp)
            inspect(tmp,COUNT,[W,H])
            tmp.replace(out)
            write(record,json.dumps(args))
        rows.append(dict(chapter=title,start_s=i*COUNT/30,left=p.parent.name,right=q.parent.name,
                         left_first=x,right_first=y,median_ms=ms[0],p95_ms=ms[1],max_ms=ms[2]))
        parts.append(f"file 'LensParts/{out.name}'")
        meta.extend(['[CHAPTER]','TIMEBASE=1/30',f'START={i*COUNT}',f'END={(i+1)*COUNT}',f'title={title}'])
        print(title,ms,flush=True)
    spec=OUT/'SensorPairs.list'
    chapters=OUT/'SensorPairs.ffmeta'
    write(spec,'\n'.join(parts)+'\n')
    write(chapters,'\n'.join(meta)+'\n')
    tmp=OUT/'SensorPairs.tmp.mp4'
    subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-y','-f','concat','-safe','0','-i',str(spec),
        '-f','ffmetadata','-i',str(chapters),'-map','0:v','-map_metadata','1','-map_chapters','1',
        '-c','copy','-movflags','+faststart',str(tmp)],check=True)
    inspect(tmp,len(PAIRS)*COUNT,[W,H])
    tags=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-of','json',str(tmp)]))
    for ch,r in zip(tags['chapters'],rows,strict=True):
        assert abs(float(ch['start_time'])-r['start_s'])<.002 and ch['tags']['title']==r['chapter']
    tmp.replace(OUT/'SensorPairs.mp4')
    export('SensorPairs_chapters.csv',rows)

def test():
    x=np.arange(361)/30
    for shift in (-10,-1,0,3,11):
        a,b,err=align(x,x+shift/30.)
        assert a-b==shift and err[-1]==0
    paths=[ROOT/f'I4_scan{i}/00_B739_outbound/Live.mp4' for i in (0,1)]
    sample=ROOT/'LensFormatTest.mp4'
    encode(paths,filters(90,90,('737-900ER   /   +2 ms','737-900ER   /   -2 ms'),'Readout test',3),sample)
    inspect(sample,3,[W,H])
    print('Alignment and native pixel layout passed')
if __name__=='__main__':
    if '--test' in sys.argv:test()
    else:
        from session_guard import claim
        with claim():assemble()
