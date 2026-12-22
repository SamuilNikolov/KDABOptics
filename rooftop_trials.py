"""Optical profiles, repeatable stream trials and timestamp-preserving H.264 exports."""
import cv2,numpy as np,threading,queue,subprocess,json,sys,os,time,math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageDraw
from sitegeo import ROOT,save_json,read_json
from runway_views import credited,font,snap,attribution,departures
from runway_gallery import labels
import bridge,weather_studio as w
from overnight import status,setup,port,replay,measure,wait_ready,BASE
models=['Equidistant','Rectilinear','Equisolid','Stereographic']
fits=['circle','width','diagonal']
# Fixed rooftop angles for six seconds of travel including both wingtips.
# passage_fit.py sweeps the aircraft convex hull to derive each offset.
# Relative yaw, relative pitch, primary HFOV, context HFOV (degrees).
passage_lenses={
    'B739':(2.310,1.392,20,50),
    'A320neo':(1.133,.774,13,43),
    'DA42':(-1.270,.448,14,42),
    'C172P':(-.322,.178,6,35),
    'DA62':(-2.329,.749,21,52),
}
def profile(p,fov,aspect=16/9,fit=1):
    return dict(projection=p,fov=float(fov),aspect=float(aspect),fit=fit)
def profiles(group,k):
    f=departures[k][1]
    if group=='native':return [profile(1,f),profile(1,24),profile(1,80,4/3),profile(0,135,16/9,2),profile(0,150,1),profile(2,190,1)]
    if group in ('cross','widecross','sky'):
        return [profile(1,90),profile(0,185,16/9,2),profile(0,180,1),profile(2,185,1),profile(3,185,1),profile(1,90,4/3)]
    if group in ('rotate','land','roll'):return [profile(1,d) for d in (6,20,32,54,80,100)]
    if group=='climb':return [profile(1,d) for d in (24,55,95,8,14,65)]
    if group=='near':return [profile(1,d) for d in (24,52,68,90,110,140)]
    if group=='outbound':return [profile(1,d) for d in (7 if k in ('A320neo','B739') else 4.25,23,46,75,105,136)]
    if group=='paired':return [profile(1,f),profile(1,24),profile(0,150,1),profile(2,190,1),profile(1,80,4/3),profile(0,135,16/9,2)]
    if group=='optical':return [profile(0,180,1),profile(2,180,1),profile(3,180,1),profile(1,92,16/9),profile(1,92,1),profile(0,180,16/9,2)]
    if group=='fit':return [profile(0,180,16/9,i) for i in [0,1,2]]+[profile(1,108,a,fit) for a,fit in [(4/3,1),(16/9,1),(16/9,2)]]
    if group=='field':return [profile(0,v,1) for v in [105,135,150,170,190,210]]
    if group=='reach':return [profile(1,v,16/9) for v in [f,12,24,45,68,92]]
    if group=='rect':return [profile(1,92,r,j) for r,j in [(1,1),(4/3,1),(16/9,1),(1,2),(4/3,2),(16/9,2)]]
    if group=='ring':return [profile(0,145,1)]*6
    raise ValueError(group)
def verify_lens(c,p,edge):
    assert all(abs(c[k]-p[k])<.001 for k in ['projection','fit','fov'])
    h=c['height']
    assert abs(edge/p['aspect']-h)<=1.01
    ref=[h,edge,math.hypot(edge,h)][p['fit']]/2
    q=math.radians(p['fov']/2)
    r=[q,math.tan(q),2*math.sin(q/2),2*math.tan(q/2)][p['projection']]
    assert math.isclose(ref/r,c['f_px'],rel_tol=2e-6)
def get_eye(f,i):
    m=f.meta;e=m['edge'];c=m['cameras'][f'cam{i}'];h=c.get('height',e)
    if getattr(f,'row_offset',0):
        if i!=0 or f.bgr.shape!=(h,e,3) or f.row_offset*2+h!=e:
            raise ValueError('inconsistent active aperture')
        return f.bgr
    j,x=divmod(i,3);start=j*e+(e-h)//2
    return f.bgr[start:start+h,x*e:(x+1)*e]
def check_frame(a,f,configs):
    if getattr(a,'cables',False) and not f.meta['weather'].get('strand_filter'):
        raise ValueError('cable filtering did not activate')
    if getattr(a,'wet',0) or getattr(a,'shimmer',0):
        weather=f.meta['weather']
        wet=f.meta['precipitation']['rain'] if a.wet==-1 else a.wet
        if not (math.isclose(weather['wet_pavement'],wet,abs_tol=1e-5) and
                math.isclose(weather['shimmer_urad'],a.shimmer,abs_tol=1e-4)):
            raise ValueError('unconfirmed pavement or heat settings')
    assert f.meta.get('active_sensors',6)==a.active and len(f.meta['cameras'])==a.active
    for i,p in enumerate(configs):
        c=f.meta['cameras'][f'cam{i}']
        if getattr(a,'fleet_aa',False) and c.get('moving_samples_across')!=a.cube*(4 if a.edge==3840 else 2):
            raise ValueError('high resolution aircraft buffer unavailable')
        verify_lens(c,p,a.edge)
        img=get_eye(f,i)
        assert img.std()>2
        if p['projection']==1:
            # All four corners must be valid for pinhole optics.
            cells=[img[y:y+6,x:x+6] for y in [1,len(img)-7] for x in [1,a.edge-7]]
            if min(j.mean() for j in cells)<.2:raise ValueError(('black corner',i))
        elif p['fit']==0:assert img[0,0].max()<=1
    if a.edge==3840:
        cropped=getattr(a,'window_uhd',False)
        if (a.active!=1 or f.bgr.shape!=((2160 if cropped else 3840),3840,3)
                or getattr(f,'row_offset',0)!=(840 if cropped else 0)):
            raise ValueError('unexpected UHD stream dimensions')
        return
    for i in range(a.active,6):
        y,x=divmod(i,3);e=a.edge
        assert f.bgr[y*e:(y+1)*e,x*e:(x+1)*e].max()==0
def label(c,edge):
    return f"{models[c['projection']]}   /   {c['fov']:g}° {fits[c['fit']]}   /   {edge} × {c['height']}"
class Film:
    """Encode at wall speed. Hold the latest real observation between capture instants."""
    def __init__(self,a,folder,f,indices,key,fps=30):
        self.folder=folder;self.fps=fps;self.i=indices;self.key=key;self.a=a
        self.n=0;self.holds=0;self.used=[];self.origin=None;self.last=None
        self.frames=queue.Queue(10);self.error=None;self.p=None
        self.prime=getattr(a,'prime',False)
        self.rgb_copy=getattr(a,'rgb_copy',False)
        self.checksums=[]
        self.parallel=getattr(a,'parallel_film',False)
        self.compose_ms=[]
        self.write_ms=[];self.put_ms=[];self.peak_queue=0
        self.prime_ms=0.
        self.make(f)
        self.thread=threading.Thread(target=self.worker,daemon=True)
        self.thread.start()
    def make(self,f):
        n=len(self.i);e=self.a.edge
        self.cells=[]
        if n==1:
            self.cols=1;self.w=e;self.h=get_eye(f,self.i[0]).shape[0]
        else:
            self.cols=3 if n==6 else 2
            self.w=624 if n==6 else 944;self.h=self.w if n==6 else 532
        self.native=self.a.program=='native'
        self.atlas=getattr(self.a,'atlas_film',False)
        if self.atlas:
            assert n==6 and self.i==list(range(6)) and self.parallel and not self.native
            self.w=e
            self.h=get_eye(f,0).shape[0]
            assert all(get_eye(f,i).shape==(self.h,e,3) for i in self.i)
        if self.native:
            assert n==6 and e>=768
            self.w,self.h=576,324
        W=self.cols*self.w+16*(self.cols+1)
        H=86+math.ceil(n/self.cols)*(self.h+56)
        page=Image.new('RGB',(W,H),'#08121a');d=ImageDraw.Draw(page)
        d.text((16,10),'KDAB    /    MicaPlex',font=font(27,True),fill='#f1f7fc')
        if self.native:
            d.text((W//2,12),'Fixed 576 × 324 center crops    /    Native pixels',
                   anchor='ma',font=font(23,True),fill='#c0d2d8')
        if self.a.tag.startswith('C_'):
            hour,minute=divmod(round(self.a.hour*60),60)
            d.text((W//2,12),f'{self.a.preset.title()}    /    {hour:02}:{minute:02} UTC',
                   anchor='ma',font=font(24,True),fill='#c0d2d8')
        if self.a.program=='rigfilm':
            d.text((W//2,12),f'Six directions    /    {self.a.tilt:g}° upward tilt',
                   anchor='ma',font=font(24,True),fill='#c0d2d8')
        d.text((W-18,12),labels[self.key],anchor='ra',font=font(24,True),fill='#9edaca')
        for j,i in enumerate(self.i):
            c=f.meta['cameras'][f'cam{i}'];y,x=divmod(j,self.cols)
            l=16+x*(self.w+16);t=62+y*(self.h+56)
            name=label(c,e)
            if self.a.program=='rigfilm':
                az=math.degrees(math.atan2(*c['forward'][:2]))%360
                name=f'{az:03.0f}°    /    '+name
            d.text((l,t),name,font=font(20),fill='#c0d2d8')
            z=min(self.w/e,self.h/c['height'])
            w,h=round(e*z),round(c['height']*z)
            if self.native:w,h=self.w,self.h
            self.cells.append((i,l+(self.w-w)//2,t+34+(self.h-h)//2,w,h))
        self.back=credited(cv2.cvtColor(np.asarray(page),cv2.COLOR_RGB2BGR),f.meta)
        if n==1:
            self.back=credited(np.zeros((self.h,self.w,3),dtype='uint8'),f.meta)
            self.cells=[(self.i[0],0,0,self.w,self.h)]
        if self.back.shape[0]%2:self.back=cv2.copyMakeBorder(self.back,0,1,0,0,cv2.BORDER_REPLICATE)
        self.cred=attribution(f.meta)
        H,W=self.back.shape[:2];self.size=(W,H)
        self.file=self.folder/'Live.mp4'
        vf='scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'
        started=time.perf_counter()
        skip=['-skip_initial_bytes',str(2*self.back.nbytes)] if self.prime else []
        # The second encoder sees the same original BGR frames, prior to
        # the review encoder's chroma subsampling and lossy quantization.
        extra=[]
        if self.rgb_copy:
            assert len(self.i)==1 and not self.native
            extra=['-map','0:v:0','-an','-c:v','libx264rgb','-qp','0','-preset','ultrafast',
                   '-threads','2','-pix_fmt','bgr24','-g','30',str(self.folder/'SensorRGB.mkv')]
        preset,threads=('ultrafast','4') if self.atlas else ('veryfast','3')
        self.p=subprocess.Popen(['ffmpeg','-loglevel','error','-nostdin','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(self.fps),*skip,'-i','-','-an','-vf',vf,'-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset',preset,'-threads',threads,'-crf','15','-movflags','+faststart',str(self.file),*extra],stdin=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        if self.prime:
            # Complete two full input transfers before releasing the playhead.
            # Skip their bytes before demux, preserving the first real PTS.
            blank=bytes(self.back.nbytes)
            try:
                for _ in range(2):self.p.stdin.write(blank)
                self.p.stdin.flush()
            except OSError:
                self.p.wait(timeout=10)
                raise
            self.prime_ms=(time.perf_counter()-started)*1000
    def __call__(self,f):
        if self.error:raise self.error
        if attribution(f.meta)!=self.cred:raise ValueError('credits changed within clip')
        def sample(i):
            img=get_eye(f,i)
            if self.native:
                x,y=(img.shape[1]-self.w)//2,(img.shape[0]-self.h)//2
                img=img[y:y+self.h,x:x+self.w]
            # stream.Subscriber has already copied pixels out of the shared slot
            # into a new ndarray. Retain those views until the worker consumes them.
            return img if self.parallel else img.copy()
        stamp=f.meta['time_s'] if getattr(self.a,'diamond_step',False) else f.captured
        packet=(stamp,f.serial,[sample(i) for i in self.i])
        entered=time.perf_counter()
        self.frames.put(packet,timeout=10)
        self.put_ms.append((time.perf_counter()-entered)*1000)
        self.peak_queue=max(self.peak_queue,self.frames.qsize())
    def compose(self,images,pool):
        t=time.perf_counter()
        back=self.back.copy()
        def paint(args):
            (_,l,r,w,h),img=args
            dst=back[r:r+h,l:l+w]
            if self.native or img.shape==dst.shape:dst[:]=img
            else:cv2.resize(img,(w,h),dst=dst,interpolation=cv2.INTER_AREA)
        # Film cells occupy disjoint rectangles. Keep the credited backdrop intact.
        pairs=zip(self.cells,images,strict=True)
        if pool is None:
            for pair in pairs:paint(pair)
        else:list(pool.map(paint,pairs))
        self.compose_ms.append((time.perf_counter()-t)*1000)
        return back
    def worker(self):
        pool=None
        try:
            if self.parallel:pool=ThreadPoolExecutor(3,thread_name_prefix='review')
            while True:
                packet=self.frames.get()
                if packet is None:break
                t,serial,images=packet
                if self.origin is None:self.origin=t
                # A simulated clock increment can differ from one video period
                # by a rounding error. Avoid assigning one frame to two slots.
                if getattr(self.a,'diamond_step',False):t-=1e-6
                # At high capture rates some inputs fall between two video slots.
                # Resolve the last eligible input only, with the same timestamps.
                if self.parallel and self.last and self.origin+self.n/self.fps<t:
                    if not self.n and getattr(self,'atlas',False):
                        self.first_views=self.last[1]
                    self.last=(self.last[0],self.compose(self.last[1],pool))
                    if not self.n and getattr(self,'atlas',False):
                        self.first_sheet=self.last[1]
                while self.origin+self.n/self.fps<t and self.last:
                    if self.used and self.last[0]==self.used[-1]:self.holds+=1
                    if self.rgb_copy:
                        import zlib
                        self.checksums.append(zlib.crc32(self.last[1]))
                    before=time.perf_counter()
                    self.p.stdin.write(self.last[1])
                    self.write_ms.append((time.perf_counter()-before)*1000)
                    self.used.append(self.last[0]);self.n+=1
                self.last=(serial,images if self.parallel else self.compose(images,None))
        except BaseException as err:self.error=err
        finally:
            if pool is not None:pool.shutdown()
    def close(self):
        if self.thread.is_alive():self.frames.put(None,timeout=25)
        self.thread.join(60)
        self.p.stdin.close()
        if self.p.wait(timeout=40) or self.error:raise self.error or RuntimeError('ffmpeg failed')
        if not self.n:raise ValueError('empty video')
        if self.atlas:
            for img,(i,x,y,w,h) in zip(self.first_views,self.cells,strict=True):
                assert np.array_equal(img,self.first_sheet[y:y+h,x:x+w]),i
            snap(self.folder/'NativeStart.png',self.first_sheet)
            save_json(self.folder/'atlas.json',dict(cells=self.cells,edge=self.a.edge,height=self.h,
                      layout='native',preset='ultrafast',threads=4,crf=15,serial=self.used[0],
                      first_cells_byte_verified=True))
            del self.first_views,self.first_sheet
        if self.rgb_copy:
            assert self.n==len(self.checksums)
            save_json(self.folder/'SensorRGB.json',dict(file='SensorRGB.mkv',pixel_format='bgr24',
                size=self.size,crc32=self.checksums,serials=self.used,fps=self.fps))
        save_json(self.folder/'encoder.json',dict(primed=self.prime,warmup_ms=self.prime_ms,
            parallel=self.parallel,composed=len(self.compose_ms),p50_compose_ms=float(np.median(self.compose_ms)),
            p95_compose_ms=float(np.percentile(self.compose_ms,95)),
            peak_depth=self.peak_queue,queue_slots=self.frames.maxsize,first_write_ms=self.write_ms[0],
            slowest_write_ms=max(self.write_ms),slowest_index=int(np.argmax(self.write_ms)),
            p95_write_ms=float(np.percentile(self.write_ms,95)),max_queue_wait_ms=max(self.put_ms),
            long_waits=sum(t>10 for t in self.put_ms),packets=len(self.put_ms)))
        save_json(self.folder/'film.json',dict(output_fps=self.fps,seconds=self.n/self.fps,size=self.size,
          frames=self.n,held_slots=self.holds,distinct_source_frames=len(set(self.used)),camera_indices=self.i,serials=self.used))
def run(sub,a):
    summary={}
    arc=a.program in ('departure','landing')
    if arc:
        import csv
        with (BASE/'Review/runway_arc.csv').open(encoding='utf-8-sig') as table:
            framing={r['actor']:r for r in csv.DictReader(table) if r['kind']==a.program}
        assert set(framing)=={'B739','A320neo','DA42','C172P','DA62'} and a.mast==6.
    if a.program=='smoke':plan=[('optical','B739',0.),('fit','B739',0.),('paired','DA42',.12)]
    elif a.program=='aircraft':plan=[('paired',k,.12) for k in ['B739','A320neo','DA42','C172P','DA62']]
    elif a.program=='lenses':plan=[(q,'B739',0.) for q in ['optical','fit','field','rect','reach']]
    elif a.program=='crossing':plan=[(q,'B739',0.) for q in ['optical','fit','field','rect']]
    elif a.program=='flyby':plan=[('cross',k,.12) for k in ['B739','DA42','A320neo','C172P','DA62']]
    elif a.program=='passage' and a.runway_actor:plan=[('outbound',a.runway_actor,.12)]
    elif a.program in ('close','outbound','passage'):plan=[('near' if a.program=='close' else 'outbound',k,.12) for k in ['B739','A320neo','DA42','C172P','DA62']]
    elif a.program=='foliage':plan=[('rotate','B739',.12),('land','A320neo',.12)]
    elif a.program=='surface':plan=[('rotate','B739',.12),('rotate','DA42',.12),('land','A320neo',.12),('climb','B739',.12)]
    elif arc:plan=[(a.program,k,.12) for k in framing if not a.runway_actor or k==a.runway_actor]
    elif a.program=='regional':plan=[('rotate',k,.12) for k in ('DA42','DA62','C172P')]
    elif a.program=='shadow':plan=[('rotate',k,.12) for k in ('B739','A320neo','DA42','DA62','C172P')]
    elif a.program=='windcone':plan=[('rotate','DA42',.12)]
    elif a.program=='shutter':plan=[('outbound',k,.12) for k in ('B739','DA42','C172P')]
    elif a.program=='latency':plan=[('paired','B739',.12)]*3
    elif a.program=='native':plan=[('native',k,.12) for k in ('B739','A320neo','C172P','DA42','DA62')]
    elif a.program in ('rigfilm','rigbench'):
        if a.active!=6:raise ValueError('the ring requires six active cameras')
        plan=[('ring','B739',.12)]*(3 if a.program=='rigbench' else 1)
    else:plan=[(a.program,'B739',.12)]
    for n,(name,key,radius) in enumerate(plan):
        case=f'{n:02d}_{key}_{name}'
        target=a.out/case
        target.mkdir(exist_ok=False)
        status(a,'setup',case=case)
        t,stamp=setup(a,key,radius)
        if arc:
            shot=framing[key]
            cfg=[profile(1,float(shot[k])) for k in ('primary','context')][:a.active]
            t=float(shot['center_s'])
        else:cfg=profiles(name,key)[:a.active]
        if a.program=='passage':
            if a.mast!=6:raise ValueError('passage requires the six metre mounting point')
            dy,dp,primary,context=passage_lenses[key]
            cfg=[profile(1,d) for d in (primary,context)][:a.active]
        if name=='widecross':cfg[0]=profile(2,185,16/9,2)
        if name=='sky':cfg[0]=profile(0,190,1,1)
        if name=='ring':
            from fisheye_layout import commands
            rig=read_json('Data/rig.json')
            poses=[]
            for _,cid,packet in commands(pitch=a.tilt,radius=radius):
                packet.pop('t')
                packet['up']+=a.mast-rig['mast_m']
                poses.append(dict(kind='camera',id=cid,**packet))
            port('poses','scene',items=poses)
            cfg=[profile(a.model,a.field,a.ratio,a.fit) for _ in range(6)]
            if a.program=='rigfilm':
                t+=14.
                replay(t,0)
        if name not in ('paired','ring'):
            # Matched boresight for comparing projections, with no changing camera poses.
            fleet=__import__('flight').Fleet()
            from runway_views import Lens,axes
            rig=read_json('Data/rig.json')
            eye=Lens(rig,rig['cameras'][0]).eye+[0,0,a.mast-rig['mast_m']]
            if a.program=='crossing' or name in ('cross','widecross','sky','near'):
                delta=np.arange(12,46,.02)
                track=fleet.at(fleet.event(key,'liftoff')+delta)[key][:,:3]
                t=fleet.event(key,'liftoff')+float(delta[np.argmin(np.linalg.norm(track-eye,axis=1))])
            if name=='outbound':
                t=fleet.event(key,'liftoff')+(14.2 if key in ['A320neo','B739'] else 14.)
            if name in ('rotate','roll','land','climb'):
                t=fleet.event(key,'touchdown' if name=='land' else 'liftoff')+{'rotate':.35,'roll':-6,'land':1.,'climb':12.}[name]
            replay(t,0)
            pose=fleet.at(t)[key]
            vec=pose[:3]+np.array([0,0,4.7 if key in ['A320neo','B739'] else 1.25])@axes(*pose[3:])-eye
            heading=float((np.degrees(np.arctan2(vec[0],vec[1]))-rig['heading_deg']+180)%360-180)
            pitch=float(np.degrees(np.arctan2(vec[2],np.linalg.norm(vec[:2]))))
            if a.program=='passage':
                heading+=dy
                pitch+=dp
            if arc:
                heading=float(shot['yaw'])
                pitch=float(shot['pitch'])
            port('poses','scene',items=[dict(kind='camera',id=f'cam{i}',forward=radius*math.cos(i*math.pi/3),right=radius*math.sin(i*math.pi/3),up=a.mast-rig['mast_m'],heading=heading,pitch=pitch,roll=0) for i in range(6)])
        for j,c in enumerate(cfg):port('format',f'cam{j}',**c)
        f=wait_ready(a,sub,t,stamp)
        if a.program=='shutter':
            if f.meta['shutter_samples']!=a.temporal:raise ValueError('shutter configuration')
            if a.temporal==1 and key in ('B739','DA42'):
                from verify_integration import reference
                f=reference(a,sub,t,stamp,target)
            elif a.fleet_aa and key in ('B739','DA42'):
                from verify_integration import repeat_paused
                f=repeat_paused(a,sub,t,target)
        check_frame(a,f,cfg)
        if name=='ring':
            cameras=list(f.meta['cameras'].values())
            delta=np.diff(np.array([v['enu'] for v in cameras+[cameras[0]]]),axis=0)
            assert np.max(abs(np.linalg.norm(delta,axis=1)-radius))<.001
            unit=np.array([v['forward'][:2] for v in cameras])
            unit/=np.linalg.norm(unit,axis=1)[:,None]
            assert np.allclose((unit*np.roll(unit,1,axis=0)).sum(1),.5,atol=.0001)
            if a.depth_check:
                from depth_stills import capture
                f=capture(a,sub,t,stamp)
                check_frame(a,f,cfg)
        for j in range(a.active):snap(target/f'Camera{j}.png',credited(get_eye(f,j),f.meta))
        snap(target/'Array.png',credited(f.bgr,f.meta))
        if a.program not in ('latency','rigbench') and not getattr(a,'transport_only',False):
            indices=list(range(min(2,a.active))) if name=='paired' else list(range(a.active))
            if getattr(a,'film_eye',None) is not None:indices=[a.film_eye]
            if len(indices) not in (1,2,6):raise ValueError('record one, two or six sensors')
            film=Film(a,target,f,indices,key)
        else:film=None
        status(a,'recording',case=case,loaded=f.meta.get('google_progress'))
        origin=t-a.duration*(.57 if name=='paired' else .5)
        if getattr(a,'diamond_step',False):a.step_origin=origin
        replay(origin-.45,1)
        try:summary[case]=measure(a,sub,target,a.duration,film)
        finally:
            if film:film.close()
        save_json(a.out/'bench.json',summary)
        if getattr(a,'preview_test',None):
            from live_pacing import preview_trial
            status(a,'preview timing',case=case)
            preview_trial(a,sub,target,t,n)
        status(a,'measured',case=case,fps=summary[case]['delivery_fps'])
