"""Check the 6-camera native array films against their first uncompressed observations."""
import subprocess,csv
import cv2,numpy as np
from night_report import ROOT,OUT,read,write
from passage_check import hull,directions,lens_from_record,Fleet,export

def footprint(folder,fleet):
    """Actual delivered poses before playback holds. Geometry only."""
    meta=read(folder/'trial.json')
    assert meta['actor']=='B739'
    log=np.genfromtxt(folder/'timestamps.csv',delimiter=',',names=True)
    times=log['scene_s']
    assert np.all(np.diff(times)>0)
    assert set(read(folder/'film.json')['serials'])<=set(log['serial'])
    eyes=[lens_from_record(dict(edge=meta['edge'],cameras=meta['lenses']),i,True) for i in range(6)]
    points=hull(meta['actor'])
    xyz=directions(fleet,meta['actor'],times,eyes[0],points)+eyes[0].eye
    spans=[]
    for eye in eyes:
        uv,ok=eye.project(xyz)
        sizes=np.ptp(uv,axis=1).max(axis=1)
        spans.append(np.where(ok.all(axis=1),sizes,0.))
    ordered=np.sort(spans,axis=0)[::-1]
    assert np.isfinite(ordered).all()
    def pct(mask):return round(float(mask.mean()*100),2)
    def q(i,p):return round(float(np.percentile(ordered[i],p)),2)
    return dict(run=folder.parent.name,captures=len(times),hull_vertices=len(points),
                fully_inside_pct=pct(ordered[0]>0),two_inside_pct=pct(ordered[1]>0),
                best_min_px=q(0,0),best_p05_px=q(0,5),best_median_px=q(0,50),
                best_p95_px=q(0,95),best_max_px=q(0,100),second_median_px=q(1,50),
                two_16px_pct=pct(ordered[1]>=16),two_32px_pct=pct(ordered[1]>=32))

def page(rows,measurements):
    sections=[]
    fleet=Fleet()
    spans=[]
    for r in rows:
        tag=r['tag']
        source='../'+tag+'/00_B739_ring/'
        data=[m for m in measurements if m[0]==tag]
        assert [m[1] for m in data]==list(range(6))
        path=ROOT/tag/'00_B739_ring'
        actual=read(path/'trial.json')['stats']
        span=footprint(path,fleet)
        spans.append(span)
        assert abs(actual['wall_speed']-1)<.02
        title=f"{r['fov']:g}° {r['model']} · {r['width']} × {r['height']}"
        sections.append(f"""<article>
        <h2>{title}</h2>
        <p>{r['fit'].capitalize()} fit · {r['pitch_deg']:g}° tilt · {r['delivery_fps']:.1f} fps delivered · {r['held']} held slots out of {r['recorded_frames']} · {r['p95_age_ms']:.0f} ms frame age at p95</p>
        <video controls preload="none" aria-label="{title}" poster="{source}NativeStart.png" src="{source}Live.mp4"></video>
        <p class="links"><a href="{source}Live.mp4">MP4</a> <a href="{source}NativeStart.png">First frame at full size</a> <a href="{source}timestamps.csv">Timing</a></p>
        <p>Sampled sky coverage {r['sky_pct']:g}% · Two or more views {r['stereo_sky_pct']:g}% · Horizon coverage {r['horizon_pct']:g}% · Zenith in {r['zenith_eyes']} cameras</p>
        <p>Aircraft center in at least {r['center_min_views']} views during the flight. Lowest first-frame PSNR across six cameras {min(m[5] for m in data):.1f} dB.</p>
        <p>Median 737 span in the two largest complete views was {span['best_median_px']:g} and {span['second_median_px']:g} px. Two cameras fit the hull at 16 px or more in {span['two_16px_pct']:g}% of captures.</p></article>""")
    assert sections
    export('array_scale.csv',spans)
    write(OUT/'Array.html','''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Six synchronized views | KDAB</title><style>
    body{background:#08121a;color:#f1f7fc;font:16px/1.55 "Segoe UI",sans-serif;max-width:1440px;margin:auto;padding:4vw}
    a{color:#9edaca}h1{font-size:clamp(2rem,4vw,3.2rem);line-height:1.12;margin:.65em 0 .4em}
    h2{margin:0;font-weight:600}p{color:#c0d2d8;margin:.6em 0;max-width:92ch}
    article{border-top:1px solid #364b59;padding:1.7em 0;margin-top:1.4em}video{width:100%;display:block;margin:1.2em 0}
    .links{display:flex;flex-wrap:wrap;gap:1.4rem}</style>
    <nav><a href="index.html">KDAB / MicaPlex</a></nav>
    <h1>Six synchronized rooftop views</h1>
    <p>Each frame combines six views of the same simulated instant, 60° apart. Each lens keeps its native pixels before video compression. The runs replay the same Boeing 737 pass separately at normal speed.</p>
    <p>The 30 fps player repeats the last frame when needed. The delivery rate measures complete sets of six before playback. Coverage uses 86,400 equal-area sky samples, 720 horizon samples and a separate zenith check. Coverage and aircraft center counts describe lens geometry only. Trees and buildings can block the view.</p>
    <p>Span uses the longer side of the aircraft bounding box. At each capture we project the hull vertices, count a view only if all vertices fit, and assign zero to missing views. The two largest views can change during the pass. The 16 and 32 pixel thresholds illustrate angular sampling, independent of blur, contrast and visibility.</p>
    <p class="links"><a href="atlas.csv">Encoding checks</a><a href="array_coverage.csv">Coverage and timing</a><a href="array_scale.csv">Aircraft size by sensor</a></p>'''+''.join(sections)+'</html>')

def check(p):
    film=read(p/'film.json')
    a=read(p/'atlas.json')
    assert a['first_cells_byte_verified'] and a['serial']==film['serials'][0]
    assert film['camera_indices']==list(range(6)) and len(a['cells'])==6
    assert len(film['serials'])==film['frames'] and np.all(np.diff(film['serials'])>=0)
    im=cv2.imdecode(np.fromfile(p/'NativeStart.png',np.uint8),cv2.IMREAD_COLOR)
    assert list(im.shape[1::-1])==film['size']
    raw=subprocess.check_output(['ffmpeg','-v','error','-threads','2','-i',str(p/'Live.mp4'),
        '-frames:v','1','-vf','scale=in_color_matrix=bt709:in_range=tv','-pix_fmt','bgr24','-f','rawvideo','-'])
    v=np.frombuffer(raw,np.uint8).reshape(im.shape)
    b=read(p.parent/'bench.json')[p.name]
    mask=np.zeros(im.shape[:2],np.uint8)
    for expected,(i,x,y,w,h) in enumerate(a['cells']):
        assert i==expected and (w,h)==(a['edge'],a['height'])
        mask[y:y+h,x:x+w]+=1
        src=im[y:y+h,x:x+w]
        out=v[y:y+h,x:x+w]
        diff=cv2.absdiff(src,out)
        assert src.shape==(h,w,3) and src.std()>2 and diff.mean()<8
        yield [p.parent.name,i,w,h,a['serial'],round(cv2.PSNR(src,out),2),round(diff.mean(),3),
               round(b['delivery_fps'],2),film['frames'],film['held_slots']]
    assert mask.max()==1 and mask.sum()==6*w*h

if __name__=='__main__':
    rows=[]
    for i in range(6):
        p=ROOT/f'R5_array{i}'/'00_B739_ring'
        if read(p.parent/'state.json',{}).get('stage')=='complete':
            r=list(check(p))
            print(p.parent.name,r[0][-3:],'min PSNR',min(j[5] for j in r))
            rows+=r
    if rows:
        with (OUT/'atlas.csv').open('w',newline='') as f:
            writer=csv.writer(f)
            writer.writerow('run eye width height first_serial first_psnr_db first_mae rig_fps frames held'.split())
            writer.writerows(rows)
        from night_coverage import study_ring
        page(study_ring('R5_array','array_coverage.csv'),rows)
