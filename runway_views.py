"""Rooftop inspection cameras, with ground-truth captions only. No image inference."""
from pathlib import Path
from html.parser import HTMLParser
import numpy as np,cv2,json,time,math
from PIL import Image,ImageDraw,ImageFont
import bridge
from sitegeo import ROOT,read_json,save_json
from optics import Lens,axes
from flight import Fleet
class Credits(HTMLParser):
    def __init__(self):
        super().__init__();self.parts=[]
    def handle_data(self,d):
        if d.strip():self.parts.append(d.strip())
    def handle_starttag(self,tag,attrs):
        if tag=='img' and dict(attrs).get('alt'):self.parts.append(dict(attrs)['alt'])
def attribution(m):
    p=Credits();p.feed(m.get('map_credits',''))
    return '   ·   '.join(dict.fromkeys(['Google Maps' if 'google_progress' in m else 'Cesium','USGS 3DEP / National Map',*p.parts]))
def font(n,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf',n)
def credited(img,m):
    h,w=img.shape[:2]
    s=attribution(m)
    f=font(max(14,w//90),True)
    lines=['']
    for word in s.split(' '):
        if f.getlength(lines[-1]+' '+word)>w-38:lines.append('')
        lines[-1]+=' '+word
    dh=f.size+10
    b=Image.new('RGB',(w,h+dh*len(lines)+10),'#10181f')
    b.paste(Image.fromarray(img[:,:,::-1]),(0,0))
    draw=ImageDraw.Draw(b)
    for i,l in enumerate(lines):draw.text((12,h+6+dh*i),l,font=f,fill='white')
    return cv2.cvtColor(np.asarray(b),cv2.COLOR_RGB2BGR)
def snap(path,img):
    path.write_bytes(cv2.imencode('.png',img)[1].tobytes())
departures={'B739':(6.8,8.),'A320neo':(5.8,7.),'C172P':(7.,4.1),'DA42':(6.2,4.5),'DA62':(6.5,5.)}
def setup_subject(args):
    """Two static inspection lenses next to four wide views. No follow camera."""
    fleet=Fleet()
    key=args.subject
    dt,fov=departures[key]
    rig=read_json('Data/rig.json')
    z=args.mast-rig['mast_m']
    eye=Lens(rig,rig['cameras'][0]).eye+[0,0,z]
    t=fleet.event(key,'liftoff')+dt
    v=fleet.at(t)[key]
    vec=v[:3]+np.array([0,0,4.7 if key in ('A320neo','B739') else 1.25])@axes(*v[3:])-eye
    az=float(np.degrees(np.arctan2(vec[0],vec[1]))%360)
    el=float(np.degrees(np.arctan2(vec[2],np.linalg.norm(vec[:2]))))
    poses=[]
    for i,(a,e) in enumerate([(az,el-.06),(az,el),(258,7),(315,6),(90,6),(232,4)]):
        theta=math.radians(i*60)
        poses.append(dict(kind='camera',id='cam'+str(i),forward=args.radius*math.cos(theta),right=args.radius*math.sin(theta),
            up=z,heading=(a-rig['heading_deg']+180)%360-180,pitch=e,roll=0))
    stamp=time.time()
    bridge.hub.push('poses','scene',dict(t=stamp,items=poses))
    bridge.hub.push('replay','fleet',dict(t=stamp,seconds=t,rate=0))
    return t
def capture(sub,args):
    import weather_studio as w
    out=ROOT/'Results'/'Hybrid'/('Focused' if args.hybrid else 'Local')
    out.mkdir(exist_ok=True,parents=True)
    fleet=Fleet()
    rig=read_json('Data/rig.json')
    height=6.
    base=Lens(rig,rig['cameras'][0]).eye+[0,0,height-rig['mast_m']]
    settings=w.options(args)
    stamp=w.submit(w.config(**settings))
    bridge.limits['fov']=(4,240)
    stamp+=1
    for i in range(6):
        bridge.hub.push('response',f'cam{i}',dict(t=stamp,sigma_center_px=.35,sigma_rim_px=.76,falloff_ev=.63,fringe_px=.3))
    specs=[('B739',6.8,8),('A320neo',5.8,7),('C172P',7,4.1),('DA42',6.2,4.5),('DA62',6.5,5),
           ('B739',3,7),('A320neo',2.6,6),('B739',10,8),('A320neo',9,9)]
    results=[]
    for idx,(k,delta,field) in enumerate(specs):
        stamp+=1
        t=fleet.event(k,'liftoff')+delta
        state=fleet.at(t)[k]
        aim=state[:3]+np.array([0,0,4.7 if k in ['B739','A320neo'] else 1.25])@axes(*state[3:])
        vec=aim-base
        az=np.degrees(np.arctan2(vec[0],vec[1]))%360
        el=np.degrees(np.arctan2(vec[2],np.linalg.norm(vec[:2])))
        poses=[]
        cfg=w.config(**settings)
        for i,(a,e,fov) in enumerate([(az,el-.06,field),(az,el,24),(258,7,112),(315,6,115),(90,6,125),(232,4,82)]):
            theta=math.radians(i*60)
            poses.append(dict(kind='camera',id='cam'+str(i),forward=.12*math.cos(theta),right=.12*math.sin(theta),up=height-rig['mast_m'],heading=float((a-rig['heading_deg']+180)%360-180),pitch=float(e),roll=0))
            bridge.hub.push('lens','cam'+str(i),dict(t=stamp,ev=cfg[3][2]['ev'],fov=fov))
        bridge.hub.push('poses','scene',dict(t=stamp,items=poses))
        bridge.hub.push('replay','fleet',dict(t=stamp,seconds=t,rate=0))
        start=time.monotonic()
        end=start+(max(75,args.seconds-45) if idx==0 else 330 if args.hybrid else 40)
        n=0
        while True:
            frame=sub.read(90 if args.hybrid else 15);m=frame.meta
            if m['rejected']:raise ValueError(('Unreal rejected inputs',m['accepted'],m['rejected']))
            if time.monotonic()>end:raise TimeoutError((idx,m.get('google_progress'),m.get('google_meshes'),m.get('hybrid_ready'),m['settled'],m['time_s']))
            if not m['settled'] or abs(m['time_s']-t)>.001 or abs(m['seek_stamp']-stamp)>.0001:continue
            if args.hybrid and (time.monotonic()-start<3 or not m.get('hybrid_ready') or m.get('google_progress',0)<99.99):
                n=0
                continue
            c=m['cameras']['cam0']
            if abs(c['fov']-field)>.001 or not c['direct']:continue
            if np.linalg.norm(np.array(c['forward'])-axes(az,el-.06)[0])>1.e-5:continue
            n+=1
            if n>=6:break
        side=args.edge
        for i,view in enumerate(('Detail','Context','Wide','City','Campus','South')):
            if idx and i>=2:continue
            j,x=divmod(i,3)
            image=frame.bgr[j*side:(j+1)*side,x*side:(x+1)*side]
            if i<=1:
                s=side//2;dx=int(side*.431);dy=int(dx*9/16)
                image=image[s-dy:s+dy,s-dx:s+dx]
            snap(out/f'{idx:02d}_{k}_{view}.png',credited(image,m))
        datum=dict(index=idx,subject=k,seconds=t,after_liftoff=delta,range_m=float(np.linalg.norm(vec)),azimuth=float(az),pitch=float(el-.06),
            field=field,camera=c,credits=attribution(m),weather=m['weather'],meshes=m.get('google_meshes'),progress=m.get('google_progress'))
        results.append(datum)
        save_json(out/'Shots.json',results)
        print(idx,k,'Google meshes',datum['meshes'],'mean',round(float(frame.bgr.mean()),2),flush=True)
