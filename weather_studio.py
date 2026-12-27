"""Local KDAB visual weather studio. No perception models or reports are loaded."""
import os,sys,math,time,subprocess,json,threading,argparse,datetime
from pathlib import Path
from urllib.request import Request,urlopen
from stream import Subscriber
from session_guard import one_session,TrialCompletion
import bridge,cv2,numpy as np
import studio_profile
use_realistic=False
root=Path(__file__).resolve().parent
output=root/'Results'/'WeatherStudio'
# coverage, density, base, depth, fog, rain, snow, east wind, north wind, sun multiplier, fill
presets={
 'clear':(0,1,1450,1800,.004,0,0,0,0,1,1.25),
 'scattered':(.64,.95,1350,1900,.009,0,0,3,1,.9,1.4),
 'overcast':(.77,1.25,730,2500,.021,0,0,4,0,.46,1.9),
 'fog':(.67,.85,350,1200,.139,0,0,0,0,.42,1.85),
 'rain':(.72,1.1,680,2200,.045,.65,0,3,-2,.48,1.8),
 'storm':(.87,1.65,430,3100,.079,1,0,10,-3,.29,1.95),
 'snow':(.7,.87,560,1800,.05,0,.95,1,.6,.55,1.85),
 'haze':(.23,.6,1500,1500,.073,0,0,2,.5,.8,1.3)}
keys='coverage density base_m thickness_m fog_density rain snow east_mps north_mps transmission sky_factor'.split()
def sun(day,hour):
    # Approximate geometric solar direction from Julian day, UTC, no refraction.
    if not 0<=hour<24:raise ValueError('hour must be in [0,24)')
    d=(datetime.date.fromisoformat(day)-datetime.date(2000,1,1)).days+(hour-12)/24
    lon,lat=bridge.read('rig.json')['mount_lon_lat']
    r=math.radians
    g=r((357.529+.98560028*d)%360)
    lam=r((280.459+.98564736*d+1.915*math.sin(g)+.02*math.sin(2*g))%360)
    e=r(23.439-.00000036*d)
    ra=math.atan2(math.cos(e)*math.sin(lam),math.cos(lam))
    dec=math.asin(math.sin(e)*math.sin(lam))
    ha=r((280.46062+360.98564737*d+lon)%360)-ra
    p=r(lat)
    up=math.sin(p)*math.sin(dec)+math.cos(p)*math.cos(dec)*math.cos(ha)
    east=-math.cos(dec)*math.sin(ha)
    north=math.cos(p)*math.sin(dec)-math.sin(p)*math.cos(dec)*math.cos(ha)
    return math.degrees(math.atan2(east,north))%360,math.degrees(math.asin(up))
subject_fields=None
viewer_format=None
projections=('equidistant','rectilinear','equisolid','stereographic')
fits=('circle','width','diagonal')
ratios={'1:1':1.,'4:3':4./3.,'16:9':16./9.}
def set_viewer_format(projection,sensor,fit):
    global viewer_format
    if projection=='rectilinear' and fit=='circle':raise ValueError('rectilinear requires width or diagonal fit')
    viewer_format=dict(projection=projections.index(projection),aspect=ratios[sensor],fit=fits.index(fit))
def image_gate(frame,index):
    if not index:return frame.bgr
    e=frame.bgr.shape[0]//2
    y,x=divmod(index-1,3)
    h=frame.meta['cameras'][f'cam{index-1}'].get('height',e)
    start=y*e+(e-h)//2
    return frame.bgr[start:start+h,x*e:(x+1)*e]
def config(preset='scattered',day='2026-06-21',hour=17,primary_field=None,context_field=None,**options):
    if preset not in presets or set(options)-set(keys+['ev','sun_lux','sun_elevation','sun_azimuth','field']):raise ValueError('invalid preset or parameter')
    d=dict(zip(keys,presets[preset],strict=True))
    if use_realistic:d.update(studio_profile.weather[preset])
    d.update({k:v for k,v in options.items() if v is not None})
    az,el=sun(day,hour)
    az=d.get('sun_azimuth',az);el=d.get('sun_elevation',el)
    if not 0<=d['transmission']<=1:raise ValueError('transmission range is 0 to 1')
    lux=d.get('sun_lux',d['transmission']*(90000*max(0,math.sin(math.radians(el)))**.42+max(.2,3000*min(1,2**(el/1.4)))))
    # The local imagery includes baked illumination. Bound gain as the direct
    # light falls below the horizon and let heavy weather darken the scene.
    exposure=max(12.4,min(16,14+math.log2(max(lux,1)/65000)))
    exposure+=max(0,.78-d['transmission'])*2.45
    if el<4:exposure+=min(3.6,(4-el)*.34)
    if use_realistic and options.get('sky_factor') is None:
        d['sky_factor']+=(2.7-d['sky_factor'])*studio_profile.sunlight_lift(preset,el)
    ev=d.get('ev',exposure-(studio_profile.compensation(preset,el) if use_realistic else 0.))
    pkt=[('weather','site',dict(sun_azimuth=az,sun_elevation=el,sun_lux=lux,sky_factor=d['sky_factor'],fog_density=d['fog_density'])),
        ('clouds','site',{k:d[k] for k in keys[:4]}),('precipitation','site',{k:d[k] for k in keys[5:9]})]
    if not 30<=d.get('field',135)<=240:raise ValueError('wide field must be 30 to 240')
    if viewer_format and viewer_format['projection']==1 and d.get('field',135)>155:raise ValueError('rectilinear limit is 155 degrees')
    fovs=[subject_fields[i] if subject_fields and i<2 else d.get('field',135) for i in range(6)]
    for i,width in enumerate((primary_field,context_field)):
        if width is None:continue
        if not subject_fields:raise ValueError('primary and context lenses require subject mode')
        if not 4<=width<=155:raise ValueError('subject fields must be 4 to 155 degrees')
        fovs[i]=width
    pkt.extend(('lens','cam'+str(i),dict(fov=fovs[i],ev=ev)) for i in range(6))
    if viewer_format:
        for i in range(6):
            pkt.append(('format','cam'+str(i),dict(viewer_format,fov=pkt[i+3][2]['fov'])))
    for kind,key,row in pkt:bridge.validate(kind,key,dict(t=1,**row))
    return pkt
write_lock=threading.Lock()
def submit(packets):
    with write_lock:
        stamp=time.time()
        for kind,key,row in packets:
            # Format and exposure share the same UE sensor update clock.
            bridge.hub.push(kind,key,dict(t=math.nextafter(stamp,math.inf) if kind=='format' else stamp,**row))
        return stamp

class Control(bridge.Handler):
    def do_POST(self):
        if self.path!='/v1/environment':
            if self.path.startswith(('/v1/report/','/v1/vision/')):return self.reply(404,{'error':'visuals only'})
            return super().do_POST()
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=4096 or self.headers.get_content_type()!='application/json':
                self.close_connection=True
                raise ValueError('expected application/json up to 4096 bytes')
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict) or not all(isinstance(v,str) if k in ('day','preset') else type(v) in (int,float) and math.isfinite(v) for k,v in data.items()):
                raise ValueError('invalid weather data')
            pkt=config(**data)
            stamp=submit(pkt)
            self.reply(202,dict(t=stamp,settings=pkt[:3],lens=pkt[3][2]))
        except (TypeError,ValueError,OverflowError) as e:self.reply(400,{'error':str(e)})
def remote(settings):
    req=Request('http://127.0.0.1:49009/v1/environment',data=json.dumps(settings).encode(),headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=4) as rx:return json.load(rx)
def render_test(sub,args):
    stages=[('clear',17),('scattered',17),('overcast',17),('rain',17),('storm',17),('snow',17),('fog',17),('scattered',23.55),('clear',11.1),('clear',4)]
    bridge.hub.push('replay','fleet',dict(t=1,seconds=args.start,rate=0))
    for i,(name,h) in enumerate(stages):
        settings=dict(preset=name,day=args.day,hour=h,field=args.field)
        stamp=remote(settings)['t']
        accepted=[]
        end=time.monotonic()+32
        while len(accepted)<5:
            frame=sub.read(12)
            if time.monotonic()>end:raise TimeoutError(str(frame.meta.get('weather')))
            m=frame.meta
            w=dict(m['weather'],precipitation=m.get('precipitation',{}))
            if not m['settled'] or any(abs(r.get('t',-1)-stamp)>.00001 for r in (w,w.get('clouds',{}),w['precipitation'])):continue
            assert m['rejected']==0 and all(abs(c['fov']-args.field)<.01 for c in m['cameras'].values())
            accepted.append(frame.captured)
            if len(accepted)==1:initial=frame.bgr.copy()
        path=output/(f'{i:02d}_'+name)
        path.with_suffix('.png').write_bytes(cv2.imencode('.png',frame.bgr)[1].tobytes())
        delta=cv2.absdiff(frame.bgr,initial).max(2)
        record=dict(**settings,weather=w,ev=m['cameras']['cam0']['ev'],hz=4/(accepted[-1]-accepted[0]),changed=int((delta>8).sum()),mean=float(frame.bgr.mean()))
        print(i,name,record['mean'],record['changed'],record['hz'],flush=True)
        path.with_suffix('.json').write_text(json.dumps(record,indent=2))
class Panel:
    title='Weather controls'
    # Slider name, option, number of integer steps per unit, minimum, maximum.
    rows=[('UTC minutes','hour',60,0,1439),('FOV deg','field',1,30,240),
          ('Cloud %','coverage',100,0,100),('Density x100','density',100,1,300),
          ('Base m','base_m',1,150,10000),('Depth m','thickness_m',1,100,7500),
          ('Fog x10000','fog_density',10000,0,2000),('Rain %','rain',100,0,100),
          ('Snow %','snow',100,0,100),('Wind E +30','east_mps',1,-30,30),
          ('Wind N +30','north_mps',1,-30,30),('Sun %','transmission',100,0,100),
          ('Sky x100','sky_factor',100,0,300)]
    def __init__(self,args):
        self.due=0
        if viewer_format and viewer_format['projection']==1:
            self.rows=[(label,k,scale,lo,155 if k=='field' else hi) for label,k,scale,lo,hi in self.rows]
        if args.subject:
            self.rows=list(self.rows)
            if args.active<=2:self.rows=[r for r in self.rows if r[1]!='field']
            self.rows.insert(1,('Subject FOV x10','primary_field',10,40,1550))
            if args.active>1:self.rows.insert(2,('Context FOV x10','context_field',10,40,1550))
        cv2.namedWindow(self.title,cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self.title,520,560)
        for label,k,steps,lo,hi in self.rows:
            cv2.createTrackbar(label,self.title,0,hi-lo,self.changed)
        self.sync(args)
    def changed(self,value):
        self.due=time.monotonic()+.45
    def sync(self,args):
        vals=dict(zip(keys,presets[args.preset]))
        if use_realistic:vals.update(studio_profile.weather[args.preset])
        if subject_fields:vals.update(primary_field=subject_fields[0],context_field=subject_fields[1])
        vals.update(options(args))
        self.positions={}
        for label,k,steps,lo,hi in self.rows:
            self.positions[k]=max(0,min(hi-lo,round(vals[k]*steps)-lo))
            cv2.setTrackbarPos(label,self.title,self.positions[k])
        self.due=0
    def poll(self,args):
        if not self.due or time.monotonic()<self.due:return
        for label,k,steps,lo,hi in self.rows:
            value=cv2.getTrackbarPos(label,self.title)
            if value!=self.positions[k]:
                setattr(args,k,(value+lo)/steps)
                self.positions[k]=value
        self.due=0
        submit(config(**options(args)))
def interactive(sub,args):
    if args.hybrid:
        from preview_credits import Footer
        footer=Footer()
    if args.subject:
        from runway_views import setup_subject
        target=setup_subject(args)
    initial=submit(config(**options(args)))
    stamp=time.time()
    if not args.ideal:
        for i in range(6):
            bridge.hub.push('response',f'cam{i}',dict(t=stamp,**studio_profile.camera_response(use_realistic)))
    idx=0 if not args.subject and args.active==6 else 1
    end=time.monotonic()+args.seconds+(args.warmup if args.hybrid else 0)
    waiting=args.hybrid
    autoplay=args.subject and getattr(args,'autoplay',False)
    cv2.namedWindow('MicaPlex',cv2.WINDOW_NORMAL)
    last_size=None
    panel=Panel(args) if args.panel else None
    while time.monotonic()<end:
        try:f=sub.read(2)
        except TimeoutError:continue
        ready=(f.meta.get('hybrid_ready') and f.meta.get('google_progress',0)>=99.99 and
               f.meta.get('settled') and f.meta['weather']['t']>=initial-.001)
        if ready and 'site_settled' in f.meta:ready=bool(f.meta['site_settled'])
        if waiting and ready:
            end=time.monotonic()+args.seconds
            waiting=False
        if autoplay and not waiting:
            bridge.hub.push('replay','fleet',dict(t=time.time(),seconds=max(0.,target-7.),rate=1))
            autoplay=False
        img=image_gate(f,idx)
        if args.hybrid:
            from runway_views import credited
            if waiting:
                # Coarse city ancestors can temporarily cover the runway.
                # Avoid showing them as representative simulator frames.
                img=np.full_like(img,(31,24,16))
                pct=min(100,max(0,f.meta.get('google_progress',0)))
                x0,y0=img.shape[1]//2,img.shape[0]//2
                label=f"KDAB    /    Loading terrain    {pct:.1f}%"
                cv2.putText(img,label,(x0-191,y0-15),cv2.FONT_HERSHEY_SIMPLEX,.66,(230,234,235),1,cv2.LINE_AA)
                cv2.rectangle(img,(x0-190,y0+10),(x0+190,y0+14),(78,74,68),-1)
                cv2.rectangle(img,(x0-190,y0+10),(x0-190+round(3.8*pct),y0+14),(176,204,150),-1)
            img=footer.apply(img,f.meta)
        if getattr(args,'playout_hz',0) and time.perf_counter()-f.received>1.0:
            img=img.copy()
            cv2.rectangle(img,(0,0),(min(img.shape[1],460),42),(31,24,16),-1)
            cv2.putText(img,'Feed paused    /    Waiting for a new frame',(10,28),
                        cv2.FONT_HERSHEY_SIMPLEX,.58,(230,234,235),1,cv2.LINE_AA)
        if img.shape!=last_size:
            last_size=img.shape
            width=min(1440,round(930*img.shape[1]/img.shape[0]))
            cv2.resizeWindow('MicaPlex',width,round(width*img.shape[0]/img.shape[1]))
        cv2.imshow('MicaPlex',img)
        c=cv2.waitKey(1)&255
        if panel:
            if cv2.getWindowProperty(panel.title,cv2.WND_PROP_VISIBLE)<1:panel=None
            else:panel.poll(args)
        if c in (27,ord('q')) or cv2.getWindowProperty('MicaPlex',cv2.WND_PROP_VISIBLE)<1:break
        if 48<=c<=48+args.active:idx=c-48
        if c==32:
            bridge.hub.push('replay','fleet',dict(t=time.time(),seconds=f.meta['time_s'],rate=0 if f.meta['rate'] else 1))
        if args.subject and c in (ord('r'),ord('p')):
            bridge.hub.push('replay','fleet',dict(t=time.time(),seconds=target-(3 if c==ord('r') else 0),rate=1 if c==ord('r') else 0))
        if c==ord('s') and (not args.hybrid or ready):
            photo=credited(f.bgr,f.meta) if args.hybrid else f.bgr
            (output/f'still_{time.time_ns()}.png').write_bytes(cv2.imencode('.png',photo)[1].tobytes())
        if c in (ord('w'),ord('['),ord(']'),ord('f')):
            if c==ord('w'):
                args.preset=list(presets)[(list(presets).index(args.preset)+1)%len(presets)]
                for k in keys:setattr(args,k,None)
            if c==ord('['):args.hour=(args.hour-.5)%24
            if c==ord(']'):args.hour=(args.hour+.5)%24
            if c==ord('f'):
                if args.subject:
                    choices=sorted(set([subject_fields[0],6,8,12,20,35,60,90]))
                    current=args.primary_field or subject_fields[0]
                    args.primary_field=next((n for n in choices if n>current),choices[0])
                else:
                    fields=[105,120,135,140,150,165,190,210]
                    if viewer_format and viewer_format['projection']==1:fields=[30,45,65,80,92,105,120,135,150]
                    args.field=fields[(fields.index(args.field)+1)%len(fields)] if args.field in fields else 135
            submit(config(**options(args)))
            if panel:panel.sync(args)
            print(args.preset,args.hour,'UTC',(args.primary_field or subject_fields[0]) if args.subject else args.field,'deg',flush=True)
    cv2.destroyAllWindows()
@one_session
def run(args,campaign=None):
    output.mkdir(parents=True,exist_ok=True)
    cmd=['C:/Program Files/Epic Games/UE_5.6/Engine/Binaries/Win64/UnrealEditor-Cmd.exe',str(root/'Sim/KDABOptics.uproject'),
        '-game','-RenderOffscreen','-nosound','-unattended','-NoSplash','-nop4','-stdout','-FullStdOutLogOutput','-ResX=960','-ResY=540',
        '-OpticsStream','-OpticsScenic','-OpticsAirline','-OpticsLayered','-OpticsMultiCube','-OpticsSampleOnly',f'-OpticsGrid={getattr(args,"grid",2)}',
        f'-OpticsEdge={args.edge}',f'-OpticsCube={args.cube}',f'-ReplayStart={args.start}','-ReplayRate=1',f'-OpticsLabSeconds={args.seconds+10+(args.warmup if args.hybrid and args.mode=="view" else 0)}',
        f'-OpticsLabParent={os.getpid()}',f'-OpticsStreamHz={getattr(args,"hz",12)}',f'-ExecCmds=t.MaxFPS {getattr(args,"cap",24)}']
    if getattr(args,'low_lag',False):cmd[-1]+=',r.OneFrameThreadLag 0'
    if getattr(args,'detail',False):cmd[-1]+=',r.MaxAnisotropy 16,r.MipMapLODBias -0.85'
    if campaign is not None:cmd+=campaign.flags(args)
    elif args.mode=='view':
        cmd.extend([f'-OpticsActive={args.active}',f'-OpticsPlates={args.active}'])
        if args.refined:
            cmd.extend(['-OpticsCrown','-OpticsCopse','-OpticsLeaf=2','-OpticsFinish','-OpticsContact'])
            if args.horizon:cmd.append('-OpticsHorizon')
            if args.active<=2:cmd.append('-OpticsDense')
            if getattr(args,'realistic',False):cmd.extend(studio_profile.renderer(args))
    trial=TrialCompletion()
    cmd.append(trial.option)
    env=os.environ.copy()
    if args.hybrid:
        from hybrid_ion import token
        env['KDAB_ION_TOKEN']=token()
        cmd+=['-OpticsHybrid',f'-CityError={args.city_error}','-LogCmds=LogHttp off,LogCesium Error']
    if args.mode=='runway' or args.subject or args.light_check or args.field<=80 or viewer_format:cmd+=['-OpticsDetail','-OpticsCacheDetail']
    log=output/('hybrid.log' if args.hybrid else 'studio.log')
    with bridge.ThreadingHTTPServer(('127.0.0.1',49009),Control) as server,log.open('wb') as f:
        job=subprocess.Popen(cmd,env=env,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            # A cold lens shader rebuild can exceed 100 s on the laptop.
            end=time.monotonic()+(300 if campaign is not None else 100)
            while ('Optics stream pid=%d '%job.pid).encode() not in log.read_bytes():
                if job.poll() is not None or time.monotonic()>end:raise RuntimeError('See '+str(log))
                time.sleep(.25)
            with Subscriber(job.pid) as sub:
                # Local scene shaders can still be warming after the stream is registered.
                sub.read(120 if campaign is not None else 55)
                if campaign is None and args.radius and not args.subject and args.mode not in ('runway','survey'):
                    import fisheye_layout
                    rig=fisheye_layout.read_json('Data/rig.json')
                    for kind,key,data in fisheye_layout.commands(pitch=args.tilt,radius=args.radius,t=time.time()):
                        data['up']+=args.mast-rig['mast_m']
                        bridge.hub.push(kind,key,data)
                if campaign is not None:
                    campaign.capture(sub,args)
                elif args.mode=='survey':
                    from site_survey import capture
                    capture(sub,args)
                elif args.mode=='runway':
                    from runway_views import capture
                    capture(sub,args)
                    if args.light_check:
                        # Reuse the warmed city and the exact rooftop positions
                        # before moving the rig to the survey viewpoints.
                        from site_survey import capture as survey
                        check=argparse.Namespace(**vars(args))
                        for name in fields:setattr(check,name,None)
                        check.preset='clear'
                        check.hour=15.
                        check.field=135
                        survey(sub,check)
                elif args.mode=='view' and getattr(args,'playout_hz',0):
                    from paced_preview import PacedPreview
                    with PacedPreview(sub,args.playout_hz,args.delay_ms,args.edge,.75 if args.reserve_frame else 0.) as preview:
                        interactive(preview,args)
                    plan=preview.plan
                    print(f'Preview ticks {plan.samples}, repeats {plan.holds}, missed ticks {plan.skips}, evicted frames {plan.evicted}')
                else:(render_test if args.mode=='review' else interactive)(sub,args)
        finally:
            server.shutdown()
            trial.finish(job,timeout=120)
    if job.returncode:raise RuntimeError(job.returncode)
fields=keys+['ev','sun_lux','sun_elevation','sun_azimuth','field']
def options(args):return {k:getattr(args,k) for k in fields+['day','hour','preset','primary_field','context_field'] if getattr(args,k,None) is not None}
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('view','review','set','runway','survey'))
    parser.add_argument('--hybrid',action='store_true',help='Stream Google Photorealistic 3D Tiles through your Cesium ion project')
    parser.add_argument('--city-error',type=float,default=16,help='Google tile screen-space error in pixels')
    parser.add_argument('--warmup',type=int,default=1200,help='extra streaming allowance in seconds for hybrid view')
    parser.add_argument('--ideal',action='store_true',help='turn off the live lens response model')
    parser.add_argument('--subject',choices=('C172P','DA42','DA62','B739','A320neo'))
    parser.add_argument('--projection',choices=projections)
    parser.add_argument('--sensor',choices=ratios)
    parser.add_argument('--fit',choices=fits)
    parser.add_argument('--active',type=int,choices=range(1,7),default=6)
    parser.add_argument('--refined',action='store_true',help='use the alternative hybrid canopy and runway materials')
    parser.add_argument('--realistic',action='store_true',help='use the tested hybrid materials and exposure settings')
    parser.add_argument('--cloud-study',type=int,choices=range(8),default=0,help='optional cloud layout for realistic viewing')
    parser.add_argument('--sun-stops',type=float,default=0.,help='experimental direct solar disk radiance increase in stops, 0 to 8')
    parser.add_argument('--scatter-percent',type=float,default=0.,help='experimental broad optical scatter as a percentage, 0 to 2.5')
    parser.add_argument('--autoplay',action='store_true',help='start subject replay after streaming completes')
    parser.add_argument('--preview-settings',action='store_true',help='print viewer parameters without starting Unreal')
    parser.add_argument('--playout-hz',type=int,default=0,help='pace the live preview at 12–60 Hz, 0 to display as received')
    parser.add_argument('--delay-ms',type=int,default=90,help='minimum capture age for paced preview, 0–180 ms')
    parser.add_argument('--reserve-frame',action='store_true',help='keep a spare exposure when possible, allowing an extra 0.75 playout interval')
    parser.add_argument('--primary-field',type=float)
    parser.add_argument('--context-field',type=float)
    parser.add_argument('--horizon',action='store_true',help='load additional terrain along the approach axes in refined view')
    parser.add_argument('--grid',type=int,choices=(1,2,3,4),default=2)
    parser.add_argument('--hz',type=int,default=30)
    parser.add_argument('--cap',type=int,default=60)
    parser.add_argument('--mast',type=float,default=6,help='mast height in metres in subject view')
    parser.add_argument('--preset',choices=presets,default='scattered')
    parser.add_argument('--day',default='2026-06-21')
    parser.add_argument('--hour',type=float,default=17,help='decimal UTC hour')
    for field in fields:parser.add_argument('--'+field.replace('_','-'),type=float,default=135 if field=='field' else None)
    parser.add_argument('--edge',type=int,choices=[512,768,896,1024,1280,1536],default=1024)
    parser.add_argument('--cube',type=int,choices=[768,896,1024,1280,1536],default=1024)
    parser.add_argument('--start',type=float,default=470)
    parser.add_argument('--seconds',type=int,default=180)
    parser.add_argument('--panel',action='store_true',help='open live weather sliders with the viewer')
    parser.add_argument('--light-check',action='store_true',help='include 3 rooftop lighting checks and the aerial survey')
    parser.add_argument('--radius',type=float,default=.12,help='live camera mounting radius in metres')
    parser.add_argument('--tilt',type=float,default=12.,help='upward pitch in degrees for the six-sector layout')
    args=parser.parse_args()
    if args.cloud_study and (not args.realistic or args.mode!='view'):
        parser.error('--cloud-study requires realistic viewing')
    if not (0<=args.sun_stops<=8 and 0<=args.scatter_percent<=2.5):
        parser.error('sun stops must be 0–8 and scatter must be 0–2.5 percent')
    if (args.sun_stops or args.scatter_percent) and (not args.realistic or args.mode!='view' or args.ideal):
        parser.error('solar and scatter controls require the realistic viewer with sensor response enabled')
    if args.realistic:
        args.refined=True
        use_realistic=True
    if args.autoplay and not args.subject:parser.error('--autoplay requires a subject, the ring already runs live')
    if args.playout_hz and (args.mode!='view' or not 12<=args.playout_hz<=60):
        parser.error('paced preview requires view and 12–60 Hz')
    if not 0<=args.delay_ms<=180:parser.error('invalid preview delay')
    if args.reserve_frame and not args.playout_hz:parser.error('--reserve-frame requires --playout-hz')
    if args.mode!='set' and not args.subject and (args.primary_field is not None or args.context_field is not None):
        parser.error('primary and context lens settings need a subject')
    if not -90<=args.tilt<=90:parser.error('tilt must be between -90 and 90')
    if not 1<=args.hz<=90 or not 1<=args.cap<=120:parser.error('invalid output rate')
    if args.refined and (not args.hybrid or args.mode!='view'):parser.error('--refined requires hybrid view')
    if args.mode!='view' and args.active!=6:parser.error('--active requires view')
    if args.projection or args.sensor or args.fit:
        if args.mode!='view':parser.error('lens options require view')
        try:set_viewer_format(args.projection or 'equidistant',args.sensor or '1:1',args.fit or 'width')
        except ValueError as exc:parser.error(str(exc))
    if args.mode=='view':
        args.low_lag=True
        args.detail=args.refined
    if args.light_check and args.mode not in ('survey','runway'):parser.error('--light-check requires runway or survey mode')
    if not .5<=args.mast<=10 or not 0<=args.warmup<=2400 or (args.hybrid and args.mode=='view' and args.seconds+args.warmup>35990):parser.error('invalid mast height or warmup time')
    if args.subject:
        if args.mode!='view':parser.error('subject is a viewer option')
        from runway_views import departures
        bridge.limits['fov']=(4,240)
        subject_fields=(departures[args.subject][1],24)
    if args.hybrid and args.mode not in ('view','runway','survey'):parser.error('hybrid mode is available for view, survey and runway')
    if not 2<=args.city_error<=32:parser.error('city error range 2..32')
    if args.mode=='set':
        remote_settings=options(args)
        config(**{k:v for k,v in remote_settings.items() if k not in ('primary_field','context_field')})
    else:config(**options(args))
    if not (5<=args.seconds<=35000 and 0<=args.start<1e8 and 0<=args.radius<=.25):parser.error('invalid duration, radius or start time')
    if args.preview_settings:
        if args.mode!='view':parser.error('--preview-settings requires view')
        print(json.dumps(dict(active=args.active,edge=args.edge,cube=args.cube,grid=args.grid,rate=args.hz,
            playout_hz=args.playout_hz,delay_ms=args.delay_ms if args.playout_hz else None,
            reserve_fraction=.75 if args.reserve_frame else 0.,
            subject=args.subject,autoplay=args.autoplay,scene=studio_profile.renderer(args) if use_realistic else [],
            response=None if args.ideal else studio_profile.camera_response(use_realistic),
            settings=config(**options(args))),indent=2))
    elif args.mode=='set':print(remote(options(args)))
    else:run(args)
