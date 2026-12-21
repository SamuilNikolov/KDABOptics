"""Optional local sensor monitor. Never writes to a lab unless --control is set."""
import argparse,math,time,threading,queue,http.client
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from functools import lru_cache
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageFont
from frame_client import Camera

root=Path(__file__).resolve().parent
out=root/'Results/Monitor'
BG='#09131d'
INK='#eff6fa'
FAINT='#a2b7c7'
PANEL='#101f2d'
LINE='#294052'
CYAN='#63e5ce'
GOLD='#ffc57a'
RED='#ff9276'
WIDTH,HEIGHT=1600,914
presets=[(105,25),(120,25),(135,25),(145,25),(160,25),(190,25),(190,12),(220,12)]
@lru_cache(None)
def font(style,size):
    return ImageFont.truetype('C:/Windows/Fonts/'+['segoeui','segoeuib','consola'][style]+'.ttf',size)

def axes(c):
    e,n,u=c['forward']
    return math.degrees(math.atan2(e,n))%360,math.degrees(math.asin(max(-1,min(1,u))))
def eye(img,i):
    size=img.shape[0]//2
    r,c=divmod(i,3)
    return img[r*size:(r+1)*size,c*size:(c+1)*size]
def rgb(a):
    return Image.fromarray(cv2.cvtColor(a,cv2.COLOR_BGR2RGB))

def clip(img,uv,w,h):
    x,y=np.rint(uv).astype(int)
    x0,y0=x-w//2,y-h//2
    x1,y1=max(0,x0),max(0,y0)
    sub=img[y1:y0+h,x1:x0+w]
    p=np.zeros((h,w,3),np.uint8)
    p[y1-y0:y1-y0+len(sub),x1-x0:x1-x0+sub.shape[1]]=sub
    return p

def draw(header,pixels,focus=-1,markers=True,status='RECORDED',control=False,message='',selection=0,airport=False):
    v,cal=header['vision'],header['calibration']
    n=cal['edge']
    assert (n*2,n*3,3)==pixels.shape
    assert all(v[k]==cal[k] for k in ('time_s','frame','edge','seek_stamp'))
    cams=cal['cameras']
    page=Image.new('RGB',(WIDTH,HEIGHT),BG)
    pen=ImageDraw.Draw(page)
    def text(x,y,s,size=18,color=INK,style=0,align='lm'):
        pen.text((x,y),str(s),font=font(style,size),anchor=align,fill=color)
    def rule(x,y,end):pen.line((x,y,end,y),LINE)
    # The scene overlays are drawn only on this display buffer.
    measured=[q for q in v['tracks'].values() if q.get('state')=='measured' and q.get('per_lens')]
    pairs=[(q['id'],p) for q in measured for p in q['per_lens']]
    pairs.sort(key=lambda k:(k[1]['camera']!=focus,k[0],k[1]['camera']))
    alerts=v['alerts']
    pen.rectangle((0,0,WIDTH,66),PANEL)
    for j in range(6):
        a=math.radians(j*60-90)
        x,y=34+math.cos(a)*13,33+math.sin(a)*13
        pen.ellipse((x-3,y-3,x+3,y+3),CYAN)
    text(65,31,'KDAB',25,INK,1)
    text(153,32,'MicaPlex   /   Optical rig',21,FAINT)
    text(566,33,status,17,CYAN if status=='LIVE' else GOLD,1)
    text(713,33,f"T + {v['time_s']:8.3f} s",20,INK,2)
    text(950,33,f"FRAME   {v['frame']}",17,FAINT,2)
    text(1210,32,f"{v['phase'].upper()}",16,INK,1)
    text(1570,33,f"{v['latency_ms']:.0f} ms   /   analysis ready",17,FAINT,0,'rm')
    for i in (range(6) if focus<0 else [focus]):
        x,y,size=(14+i%3*399,76+i//3*389,382) if focus<0 else (218,76,772)
        c=cams['cam'+str(i)]
        az,tilt=axes(c)
        im=eye(pixels,i)
        resized=cv2.resize(im,(size,size),interpolation=cv2.INTER_AREA if n>size else cv2.INTER_LINEAR)
        page.paste(rgb(resized),(x,y))
        pen.ellipse((x,y,x+size-1,y+size-1),outline=LINE)
        left=x if focus<0 else 24
        right=x+size if focus<0 else 1180
        text(left+7,y+16,f'CAM {i}',16,INK,1)
        text(right-5,y+16,f"{c['fov']:g}°",19,CYAN,1,'rm')
        text(left+7,y+size-16,f'{az:05.1f}°',15,FAINT,2)
        text(right-4,y+size-16,f'{tilt:+.1f}°',15,FAINT,2,'rm')
        if i in v.get('withheld_lenses',[]):text(left+7,y+43,'BUSY',14,GOLD,1)
        if markers:
            for name,item in pairs:
                if item['camera']!=i:continue
                x0,y0=[round(a) for a in ((np.array(item['observed_px'])+.5)*size/n+[x,y])]
                margin=13 if focus<0 else 19
                for sx in [-1,1]:
                    for sy in [-1,1]:
                        ax,ay=x0+sx*margin,y0+sy*margin
                        line=[(ax-sx*6,ay),(ax,ay),(ax,ay-sy*6)]
                        pen.line(line,BG,4)
                        pen.line(line,CYAN,2)
                if focus>=0:
                    pen.rectangle((x0-42,y0-47,x0+42,y0-24),BG)
                    text(x0,y0-36,name,14,CYAN,1,'mm')
    pen.rectangle((1210,67,WIDTH,856),PANEL)
    text(1235,98,'Image measurements',21,INK,1)
    text(1573,100,f"{len(measured)} / {len(v['tracks'])}",18,CYAN,2,'rm')
    text(1235,136,'Aircraft',16,FAINT)
    text(1450,136,'Views',16,FAINT,0,'rm')
    text(1574,136,'Residual',16,FAINT,0,'rm')
    rule(1235,155,1574)
    order=sorted(v['tracks'].values(),key=lambda q:(q['state']!='measured',q['id']))
    for idx,q in enumerate(order[:5]):
        yy=180+idx*36
        good=q['state']=='measured'
        text(1235,yy,q['id'],18,RED if q['id'] in alerts else CYAN if good else INK,1)
        if good:
            text(1450,yy,q['views'],18,INK,2,'rm')
            text(1574,yy,f"{q['angle_deg']:.2f}°",19,INK,2,'rm')
        else:text(1574,yy,q['state'].replace('_',' '),16,FAINT,0,'rm')
    if not order:text(1235,187,'Waiting for associated observations',17,FAINT)
    text(1235,361,f"{len(v['objects'])} proposals",16,FAINT)
    text(1574,361,f"{len(alerts)} alerts",16,RED if alerts else FAINT,1,'rm')
    rule(1235,386,1574)
    text(1235,415,'Sensor detail',20,INK,1)
    text(1574,415,'4×   /   raw pixels',16,FAINT,0,'rm')
    if not pairs:
        text(1235,470,'No measured track in this sample.',17,FAINT)
        text(1235,501,'Unobserved aircraft remain unknown.',16,FAINT)
    for slot in range(min(2,len(pairs))):
        name,item=pairs[(slot+selection)%len(pairs)]
        cam=item['camera']
        yy=452+slot*172
        text(1235,yy,f"CAM {cam}     {name}",16,CYAN,1)
        text(1573,yy,f"{item['angle_deg']:.2f}°",17,FAINT,2,'rm')
        patch=clip(eye(pixels,cam),item['observed_px'],84,31)
        page.paste(rgb(cv2.resize(patch,(336,124),interpolation=cv2.INTER_NEAREST)),(1236,yy+19))
    rule(1235,782,1574)
    text(1235,805,'Sensor',16,FAINT)
    text(1574,805,f"{n} × {n} px",17,INK,2,'rm')
    text(1235,834,'Cesium tiles',16,FAINT)
    text(1574,834,f"{cal['loaded_percent']:.1f}%",17,INK,2,'rm')
    rule(0,859,WIDTH)
    msg='0   All     1–6   Camera     M   Markers     Tab   Detail     Space   Hold     Esc   Close'
    if control:msg+='      F   Next preset'
    if control and airport:msg+='      A   Airport layout'
    if status=='RECORDED':msg='Archived frame     /     Fixed sensors     /     Display marks are separate from the raw image.'
    text(25,885,msg,16,FAINT)
    text(1570,885,message or f"Epoch {v['epoch']}    /    {v['clock']} clock",16,GOLD if message else FAINT,0,'rm')
    return page

def archive(name):
    if Path(name).name!=name or not name.isalnum():raise ValueError('invalid saved lab name')
    from sitegeo import read_json
    folder=root/'Results/Scenery'
    obj=read_json(folder/(name+'.json'))
    pixels=cv2.imdecode(np.fromfile(folder/(name+'.png'),np.uint8),cv2.IMREAD_COLOR)
    return {'vision':obj['latest'],'calibration':obj['calibration']},pixels

def save(h,p,tag):
    out.mkdir(exist_ok=True)
    for focus,suffix in [(-1,'Atlas'),(0,'Cam0')]:
        draw(h,p,focus).save(out/(tag+suffix+'.png'))
    print('Displayed',tag,'frame',h['vision']['frame'],'in',out.relative_to(root))

def reader(done,samples):
    while not done.is_set():
        try:
            with Camera('atlas') as feed:
                while not done.is_set():
                    try:r=feed.read()
                    except TimeoutError:continue
                    try:samples.get_nowait()
                    except queue.Empty:pass
                    samples.put_nowait(r)
        except (http.client.HTTPException,OSError,RuntimeError):
            done.wait(.35)

def change(preset,radius,height=1.5):
    from ring_control import apply
    f,p=preset
    if height==1.5:
        cal=apply(dict(fields=[f]*6,radius_m=radius,pitch=p,phase=0,ev=14,projection='equidistant'))
    else:
        from airport_layout import apply_ring
        cal=apply_ring(f,p,height,radius)
    return f"Frame {cal['frame']}   /   {f}°  {p:+d}°"

def cycle_layout(cal,height):
    from airport_layout import names,design,apply
    fields=[cal['cameras'][f'cam{i}']['fov'] for i in range(6)]
    def profile(n):return [q['fov'] for q in design(n,height)['cameras']]
    def matches(n):
        if fields!=profile(n):return False
        pitch=axes(cal['cameras']['cam1'])[1]
        return abs(pitch-design(n,height)['cameras'][1]['pitch'])<.001
    current=next((i for i,k in enumerate(names) if matches(k)),0)
    name=names[(current+1)%len(names)]
    updated=apply(name,height)
    return f"Frame {updated['frame']}   /   {name.capitalize()}   {height:g} m"

def run(a):
    cv2.setNumThreads(2)
    if a.archive:
        save(*archive(a.archive),a.archive)
        return
    done=threading.Event()
    samples=queue.Queue(1)
    thread=threading.Thread(target=reader,args=(done,samples),daemon=True)
    thread.start()
    title='KDAB Optics  |  MicaPlex'
    pool=ThreadPoolExecutor(max_workers=1)
    try:
        try:frame=samples.get(timeout=90)
        except queue.Empty:raise TimeoutError('No live lab after 90 seconds')
        if a.save:
            save(*frame,'Sample')
            return
        focus=-1;marks=True;hold=False;selection=0
        cv2.namedWindow(title,cv2.WINDOW_NORMAL|cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(title,1280,731)
        msg='';job=None;changed=True;last=time.monotonic();expires=last;state=''
        while True:
            if not hold:
                try:frame=samples.get_nowait();last=time.monotonic();changed=True
                except queue.Empty:pass
            if job and job.done():
                try:msg=job.result()
                except Exception as e:msg=str(e)[:40]
                job=None;expires=time.monotonic()+3;changed=True
            if msg and job is None and time.monotonic()>expires:msg='';changed=True
            elapsed=time.monotonic()-last
            if elapsed>10 and not hold:break
            stale=time.perf_counter()-frame[0]['vision']['captured']>1.
            if changed or (stale and state=='LIVE'):
                state='HOLD' if hold else 'STALE' if stale else 'LIVE'
                page=draw(*frame,focus,marks,state,a.control,msg,selection,a.airport)
                cv2.imshow(title,cv2.cvtColor(np.asarray(page),cv2.COLOR_RGB2BGR))
                changed=False
            k=cv2.waitKey(15)&255
            if k in [27,ord('q')] or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1:break
            if k==255:continue
            changed=True
            if k==32:hold=not hold;last=time.monotonic()
            if 48<=k<=54:focus=k-49;selection=0
            if k in (ord('m'),ord('M')):marks=not marks
            if k==9:selection+=1
            if k in (ord('f'),ord('F')) and a.control and not hold and not stale and job is None:
                c=frame[0]['calibration']['cameras']['cam0']
                current=(round(c['fov']),round(axes(c)[1]))
                ix=(presets.index(current)+1)%len(presets) if current in presets else 2
                job=pool.submit(change,presets[ix],a.radius,a.height)
                msg='Applying six lenses…'
            if k in (ord('a'),ord('A')) and a.control and a.airport and not hold and not stale and job is None:
                job=pool.submit(cycle_layout,frame[0]['calibration'],a.height)
                msg='Applying airport layout…'
    finally:
        done.set();thread.join(timeout=4)
        pool.shutdown(wait=True)
        if not a.save:cv2.destroyAllWindows()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--archive',metavar='NAME',help='Draw a saved lab result and exit without opening a window')
    mode.add_argument('--save',action='store_true',help='Draw a single live frame to disk and exit without opening a window')
    mode.add_argument('--control',action='store_true',help='Enable F for full-ring presets. Resets pose and intrinsics.')
    p.add_argument('--radius',type=float,default=.12,help='Mount radius in metres for preset changes')
    p.add_argument('--height',type=float,default=1.5,help='Preset height above the roof in metres')
    p.add_argument('--airport',action='store_true',help='Enable A for layouts with two runway views, with --control')
    arg=p.parse_args()
    if arg.airport and (not arg.control or arg.radius!=.12):p.error('airport layouts require --control and a 12 cm radius')
    if not .5<=arg.height<=10:p.error('height outside range')
    if not 0<=arg.radius<=.25:p.error('radius outside range')
    run(arg)
