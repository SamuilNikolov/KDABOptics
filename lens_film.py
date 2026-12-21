"""Simultaneous matched-angle Unreal footage. All displayed lenses share one stationary optical center per shot.

Truth is used only to center the diagnostic crops. The display has no role
in measuring tracker performance. No frame synthesis, repeat slots or retiming.
"""
from cache_trial import out as src,inputs,ROOT,read_json,save_json,np,sys,hashlib,zlib,launch_capture,SimpleNamespace
from fisheye_gallery import Fleet,animation,posed_hull,project_hull,lens_from_record,Plate,Image,ink,pale,teal,gold
from study_images import image,lens_image
from ring_control import recipe
from range_run import bridge
import cv2,time,subprocess,shutil,os

out=ROOT/'Results/FieldFilm'
fields=[105,120,135,160,190,210]
shots=[(25,1),(7,5),(23,0),(1,0),(13,5),(19,0)]
fps=12
count=60
def geometry(idx,eye,fleet):
    folder=src/'135'
    old=read_json(folder/f'{idx:02d}.json')
    first=old['plan']
    name=first['subject']
    info=fleet.info[name]
    lenses=[]
    refs=[]
    for field in fields:
        q=read_json(src/str(field)/f'{idx:02d}.json')
        assert first==q['plan']
        lenses.append(lens_from_record(q['calibration'],eye))
        refs.append(q['calibration']['cameras'][f'cam{eye}'])
    samples=[]
    for k in range(count):
        t=first['start_s']+k/fps
        pose=fleet.at(t)[name]
        m=animation(name,info,t+info['offset'])
        hull=posed_hull(name,m['gear'],m['shaft_deg'])
        state=dict(enu=pose[:3],heading_pitch_roll=pose[3:])
        targets=[]
        for lens in lenses:
            bounds=project_hull(lens,state,hull)
            assert bounds and not bounds['partial'],(idx,k)
            x,y=np.rint(bounds['center']).astype(int)
            w,h=np.subtract(bounds['box'][2:],bounds['box'][:2])
            assert w<112 and h<39 and 56<=x<=968 and 20<=y<=1004,(idx,k,x,y,w,h)
            targets.append(dict(x=int(x),y=int(y),size=bounds['size']))
        samples.append(dict(t=t,range_m=float(np.linalg.norm(pose[:3]-lenses[0].eye)),targets=targets))
    packet=recipe(dict(fields=fields,t=1,ev=14,pitch=25,phase=0,radius_m=.12,projection='equidistant'))
    for d in packet['cameras']:
        for key in ['heading','forward','right']:d[key]=packet['cameras'][eye][key]
    return dict(index=idx,eye=eye,reference=refs,samples=samples,clip=first,layout=packet)
def feed(shot,n,views):
    meta=shot['samples'][n]
    rows=[]
    for a,p in zip(views,meta['targets'],strict=True):
        x,y=p['x'],p['y']
        small=cv2.resize(a,(268,268),interpolation=cv2.INTER_AREA)
        patch=a[y-20:y+20,x-56:x+56]
        rows.append((small.copy(),patch.copy()))
    return rows

def draw(shot,n,rows):
    b=Plate(1920,1080)
    info=shot['clip']
    data=shot['samples'][n]
    name='737-900' if info['subject']=='B739' else info['subject']
    b.word(34,21,'KDAB',31,ink,True)
    b.word(151,26,'MicaPlex   /   Same view through six lenses',24,pale)
    b.word(865,21,name+'   /   '+info['phase'].capitalize(),29,teal,True)
    b.word(1471,25,f"{data['range_m']:,.0f} m",23,ink,True,'rt')
    b.word(1870,25,f"Scene time     {data['t']:8.3f} s",22,pale,False,'rt')
    for j,((small,roi),target) in enumerate(zip(rows,data['targets'],strict=True)):
        x=28+j%2*947
        y=90+j//2*301
        b.d.rounded_rectangle((x,y,x+915,y+285),radius=12,fill='#132432')
        ox=x+12;oy=y+9
        b.photo(Image.fromarray(small[:,:,::-1]),ox,oy,268,268)
        cx=ox+(target['x']+.5)*268/1024
        cy=oy+(target['y']+.5)*268/1024
        b.d.ellipse((cx-15,cy-15,cx+15,cy+15),outline=gold,width=2)
        b.word(x+309,y+18,f"{fields[j]}°",30,ink,True)
        b.word(x+433,y+27,f"{1024/fields[j]:.2f} px per degree",19,pale)
        b.word(x+869,y+22,f"{target['size']:.1f} px",24,teal,True,'rt')
        b.photo(Image.fromarray(roi[:,:,::-1]),x+309,y+65,560,200,True)
    b.word(35,1011,'Fixed eye '+str(shot['eye'])+'    /    +25° tilt    /    1024 px sensors     •     Circles and 5× crops follow simulated truth. Sizes are projected aircraft bounds.',21,pale)
    b.word(1870,1011,'12 fps    /    1× speed',20,teal,True,'rt')
    b.d.rectangle((36,1055,1870,1058),'#294052')
    b.d.rectangle((36,1055,36+1834*(n+1)/count,1058),teal)
    return b.im

def proof():
    fleet=Fleet()
    out.mkdir(parents=True,exist_ok=True)
    entries=[]
    for idx,eye in shots:
        row=geometry(idx,eye,fleet)
        views=[lens_image(image(src/str(f)/f'{idx:02d}.png')[0],eye).copy() for f in fields]
        draw(row,19,feed(row,19,views)).save(out/f'Proof_{idx:02d}.png')
        row['crc']=[zlib.crc32(a) for a in views]
        entries.append(row)
    save_json(out/'Storyboard.json',dict(inputs=inputs(),fields=fields,count=count,fps=fps,shots=entries))

def collect(sub,model,folder,noise):
    sub.latest=False
    start=sub.read(50).meta
    assert start['accepted']==start['rejected']==0 and start['settled']
    plan=read_json(folder/'Storyboard.json')
    assert plan['fields']==fields and plan['fps']==fps and plan['count']==count
    for i in range(6):bridge.hub.push('response',f'cam{i}',dict(zip(bridge.response_keys,[1,.42,.85,1.1,.38])))
    stamp=0;latency=[];records=[]
    filename=folder/f'Comparison_{os.getpid()}.mp4'
    encoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pixel_format','rgb24',
        '-video_size','1920x1080','-framerate',str(fps),'-i','pipe:0','-c:v','libx264','-threads','3','-preset','veryfast',
        '-crf','15','-vf','scale=out_color_matrix=bt709:out_range=tv','-pix_fmt','yuv420p','-colorspace','bt709',
        '-color_primaries','bt709','-color_trc','bt709','-movflags','+faststart',str(filename)],
        stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for j,shot in enumerate(plan['shots']):
            layout_stamp=j+1
            bridge.hub.push('layout','rig',dict(shot['layout'],t=layout_stamp))
            for attempt in range(4):
                stamp+=1
                check_views=None
                bridge.hub.push('replay','fleet',dict(t=stamp,seconds=shot['clip']['start_s'],rate=1))
                held=[]
                before=time.monotonic()
                while len(held)<count:
                    if time.monotonic()-before>17:raise TimeoutError('no continuous clip')
                    f=sub.read(6)
                    m=f.meta
                    if m['seek_stamp']!=stamp:continue
                    assert m['layout_stamp']==layout_stamp and m['accepted']==6+stamp+layout_stamp
                    assert m['settled'] and not m['rejected'] and m['loaded_percent']>=99.99
                    n=len(held)
                    if abs(m['time_s']-shot['samples'][n]['t'])>1e-6:break
                    if n and (held[-1][0]['frame']+1!=m['frame'] or held[-1][0]['serial']+1!=f.serial):break
                    for i,prior in enumerate(shot['reference']):
                        c=m['cameras'][f'cam{i}']
                        for k in ('enu','forward','up','right','ev','fov','cx','cy','k','direct',*bridge.response_keys[1:]):
                            assert c[k]==prior[k],(i,k,c[k],prior[k])
                    views=[lens_image(f.bgr,i) for i in range(6)]
                    rec=dict(frame=m['frame'],serial=f.serial,t=m['time_s'],shot=j,index=n)
                    if n==19:
                        # Compare all 6 views to earlier trials with genuinely independent optical centers.
                        rec['crc']=[zlib.crc32(a.copy()) for a in views]
                        if rec['crc']!=shot['crc']:
                            check_views=[a.copy() for a in views]
                    held.append((rec,feed(shot,n,views),(time.perf_counter()-f.captured)*1000))
                if len(held)==count:break
            assert len(held)==count
            if check_views:
                diffs=[]
                for angle,a in zip(fields,check_views):
                    old=lens_image(image(src/str(angle)/f"{shot['index']:02d}.png")[0],shot['eye'])
                    diffs.append(float(cv2.absdiff(old,a).mean()))
                if max(diffs)>.1:raise ValueError(('capture drift',diffs))
                held[19][0]['differences']=diffs
            for rec,rows,age in held:
                page=draw(shot,rec['index'],rows)
                raw=page.tobytes()
                rec['display_crc']=zlib.crc32(raw)
                encoder.stdin.write(raw)
                records.append(rec)
                latency.append(age)
                if rec['index']==19:page.save(folder/f"Still_{shot['index']:02d}.png")
            print(j,shot['clip']['subject'],attempt,'retries',flush=True)
    finally:
        encoder.stdin.close()
        encoder.wait(timeout=20)
    assert encoder.returncode==0 and len(records)==count*len(shots)
    filename.replace(folder/'FOV.mp4')
    return dict(frames=records,stats=sub.stats(),latency_ms=np.percentile(latency,[50,95]).tolist())

def capture():
    cv2.setNumThreads(2)
    sha=inputs()
    assert read_json(out/'Storyboard.json')['inputs']==sha
    sha['lens_film.py']=hashlib.sha256((ROOT/'lens_film.py').read_bytes()).hexdigest()
    if (out/'run.json').exists() or shutil.disk_usage(ROOT).free<8e9:raise ValueError('capture exists or low disk')
    args=SimpleNamespace(label='mount',edge=1024,step_hz=fps,cube=1536,electrons=0,scenic=True,
                         airline=True,parked=True,layered=True,multi=False,planar=False,fps_cap=12)
    launch_capture(out,args,sha,collect,230)
if __name__=='__main__':
    if sys.argv[1]=='proof':proof()
    elif sys.argv[1]=='capture':capture()
    else:raise ValueError('choose proof or capture')
