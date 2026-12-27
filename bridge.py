"""Loopback adapters for instrument control. Simulated reports never enter the pose socket."""
import optical_calibration as calibration
import json,math,socket,time,threading
from bisect import bisect_left
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from collections import deque
ROOT=Path(__file__).resolve().parent
def read(name):return json.loads((ROOT/'Data'/name).read_text(encoding='utf8'))
fleet={a['id'] for a in read('scene.json')['aircraft']}
cameras={c['id'] for c in read('rig.json')['cameras']}
targets={'truth':fleet,'report':fleet,'camera':cameras,'lens':cameras,'noise':cameras,'rig':{'rig'},'replay':{'fleet'},'weather':{'site'},'animation':fleet}
limits={'t':(0,1e11),'lat':(-90,90),'lon':(-180,180),'h':(-30000,30000),'heading':(-360,360),'pitch':(-90,90),'roll':(-180,180),
        'forward':(-10,10),'right':(-10,10),'up':(-10,10),'ev':(0,24),'fov':(30,240),'seconds':(0,1e8),'rate':(0,16),
        'sun_azimuth':(0,360),'sun_elevation':(1,89),'sun_lux':(100,120000),'fog_density':(0,.2),'sky_factor':(0,3),
        'gear':(0,1),'rpm':(0,10000),'electrons':(0,1e6),'read_e':(0,100),'seed':(0,2147483647)}
targets['clouds']={'site'}
targets['precipitation']={'site'}
limits.update(sun_elevation=(-90,90),sun_lux=(0,120000),rain=(0,1),snow=(0,1),east_mps=(-30,30),north_mps=(-30,30))
targets['calibration']=cameras
targets['response']=cameras
targets['format']=cameras
limits.update(projection=(0,3),fit=(0,2),aspect=(1,2.5))
response_keys=['t','sigma_center_px','sigma_rim_px','falloff_ev','fringe_px']
limits.update(sigma_center_px=(0,1.6),sigma_rim_px=(0,1.6),falloff_ev=(0,4),fringe_px=(-2,2))
limits.update(calibration.ranges)
limits.update(coverage=(0,1),density=(.01,3),base_m=(150,10000),thickness_m=(100,7500))
cloud_keys=['t','coverage','density','base_m','thickness_m']
limits.update(scale_m=(200,16000),billow=(0,1),sun_kelvin=(1700,12000))
limits.update(wind_east_mps=(-60,60),wind_north_mps=(-60,60))
def validate_decks(layers):
    if not isinstance(layers,list) or not 1<=len(layers)<=3:
        raise ValueError('expected one to three cloud layers')
    top=0.
    for row in layers:
        required=set(cloud_keys[1:]+['scale_m','billow'])
        if not isinstance(row,dict) or set(row) not in (required,required|{'wind_east_mps','wind_north_mps'}):
            raise ValueError('incomplete cloud layer')
        for name,value in row.items():
            lo,hi=limits[name]
            if type(value) not in (int,float) or not lo<=value<=hi:
                raise ValueError('invalid layer '+name)
        if row['base_m']<top:
            raise ValueError('cloud layers must be ordered without overlap')
        top=row['base_m']+row['thickness_m']
weather_keys=['t','sun_azimuth','sun_elevation','sun_lux','fog_density','sky_factor']
def validate(kind,key,obj):
    if kind not in targets or key not in targets[kind] or not isinstance(obj,dict): raise ValueError('unknown target')
    keys={'t','heading','pitch','roll'}|({'forward','right','up'} if kind=='camera' else {'lon','lat','h'})
    if kind=='report':keys={'t','lon','lat','h'}
    if kind=='calibration':keys=set(calibration.fields)
    if kind=='response':keys=set(response_keys)
    if kind=='lens':keys={'t','fov','ev'}
    if kind=='format':
        keys={'t','projection','fit','aspect','fov'}
        if type(obj.get('projection')) is not int or type(obj.get('fit')) is not int:raise ValueError('integer projection and fit required')
    if kind=='noise':keys={'t','electrons','read_e','seed'}
    if kind=='replay':keys={'t','seconds','rate'}
    if kind=='weather':
        keys=set(weather_keys)
        if 'sun_kelvin' in obj:keys.add('sun_kelvin')
    if kind=='clouds':
        keys=set(cloud_keys)
        if 'layers' in obj:
            keys={'t','layers'}
            validate_decks(obj['layers'])
    if kind=='precipitation':keys={'t','rain','snow','east_mps','north_mps'}
    if kind=='animation':
        keys={'t','gear','rpm'}
        if key=='C172P' and obj.get('gear')!=1:raise ValueError('C172P has fixed landing gear')
    if set(obj)!=keys:raise ValueError('expected '+', '.join(sorted(keys)))
    for name,val in obj.items():
        if kind=='clouds' and name=='layers':continue
        low,high=limits[name]
        if type(val) not in (int,float) or not low<=val<=high:raise ValueError('invalid '+name)
    if kind=='calibration':calibration.validate_profile(obj)
    if kind=='format' and obj['projection']==1 and (obj['fit']==0 or obj['fov']>155):raise ValueError('rectilinear requires width or diagonal fit and field <= 155')
    if kind=='noise':
        if type(obj['seed']) is not int:raise ValueError('integer noise seed required')
        e=obj['electrons']
        if 0<e<64 or (e==0 and obj['read_e']!=0):raise ValueError('use at least 64 electrons, or zero both fields')
    return dict(obj,id=key,kind=kind)
def validate_poses(obj):
    """One monotonic scene clock. Only physical transforms belong in this packet."""
    if not isinstance(obj,dict) or set(obj)!={'t','items'}:
        raise ValueError('expected t and items')
    items=obj['items']
    if not isinstance(items,list) or not 1<=len(items)<=12:
        raise ValueError('expected 1 to 12 poses')
    members={}
    for item in items:
        if not isinstance(item,dict) or 't' in item:raise ValueError('each pose uses the scene timestamp')
        row=item.copy()
        kind,key=row.pop('kind',None),row.pop('id',None)
        if kind not in ('truth','rig','camera') or not isinstance(key,str):
            raise ValueError('expected truth, rig or camera pose and id')
        if (kind,key) in members:raise ValueError('duplicate pose')
        members[kind,key]=validate(kind,key,dict(row,t=obj['t']))
    return members

class Hub:
    def __init__(self):
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.cache={};self.lock=threading.Lock()
        self.history=deque(maxlen=8192)
        self.observer_lock=threading.Lock()
        self.observer_timeout=.75
        self.samples={key:deque(maxlen=512) for key in fleet}
        self.vision=None
        self.encoding=threading.Lock()
        self.demo=False
    def offer_demo(self,epoch,key,obj):
        msg=validate('report',key,obj)
        with self.lock:
            if not self.demo or self.cache.get(('replay','fleet'),{}).get('t',-1)!=epoch:return False
            if self.samples[key] and msg['t']<=self.samples[key][-1]['t']:return False
            self.samples[key].append(msg)
            self.cache['report',key]=msg
            self.history.append(msg)
            return True
    def align_reports(self,t,seek):
        """Return only exact or tightly bracketed samples from the active epoch.
        No extrapolation, carry-forward, or feedback to the pose socket.
        """
        result={}
        with self.lock:
            epoch=self.cache.get(('replay','fleet'),{}).get('t',-1)
            if seek!=epoch:return result
            for key,queue in self.samples.items():
                i=bisect_left(queue,t,key=lambda q:q['t'])
                if i<len(queue) and queue[i]['t']==t:
                    result[key]={k:queue[i][k] for k in ('t','lon','lat','h')}
                elif 0<i<len(queue):
                    a,b=queue[i-1],queue[i]
                    span=b['t']-a['t']
                    if span>.25000001:continue
                    f=(t-a['t'])/span
                    point={k:a[k]+(b[k]-a[k])*f for k in ('lat','h')}
                    delta=(b['lon']-a['lon']+180)%360-180
                    result[key]=dict(point,t=t,lon=(a['lon']+delta*f+180)%360-180)
        return result
    def observe(self):
        # Each query has a fresh source port so late replies cannot contaminate a later request.
        with self.observer_lock,socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as q:
            q.settimeout(self.observer_timeout)
            q.connect(('127.0.0.1',49008))
            q.send(b'KDAB/1 state')
            state=json.loads(q.recv(16384))
            if set(state['aircraft'])!=fleet or set(state['cameras'])!=cameras:
                raise ValueError('incomplete state')
            return state
    def push_poses(self,obj):
        members=validate_poses(obj)
        msg=dict(obj,id='scene',kind='poses')
        data=json.dumps(msg,allow_nan=False,separators=(',',':')).encode()
        if len(data)>4096:raise ValueError('pose packet exceeds 4096 bytes')
        with self.lock:
            for target in [('poses','scene'),*members]:
                if self.cache.get(target,{}).get('t',-1)>=msg['t']:
                    raise ValueError('stale timestamp for '+target[1])
            self.sock.sendto(data,('127.0.0.1',49008))
            self.cache.update(members)
            self.cache['poses','scene']=msg
            self.history.append(msg)
        return msg
    def push(self,kind,key,obj):
        if key=='rig' and kind in ('layout','ring'):
            import ring_control
            return ring_control.push(self,ring_control.recipe(obj) if kind=='ring' else obj,validate)
        if (kind,key)==('poses','scene'):return self.push_poses(obj)
        msg=validate(kind,key,obj)
        if self.demo and kind=='report':raise ValueError('disable --demo to supply reports')
        with self.lock:
            prev=self.cache.get((kind,key))
            if prev and msg['t']<=prev['t']:raise ValueError('stale timestamp')
            if kind in ('calibration','lens'):
                profile=self.cache.get(('calibration',key))
                other=self.cache.get(('lens' if kind=='calibration' else 'calibration',key))
                if other and msg['t']<=other['t']:raise ValueError('stale optical update')
                if kind=='lens' and profile and not calibration.safe_slope(msg['fov'],calibration.coefficients(profile)):
                    raise ValueError('existing radial model cannot cover that field')
            if kind!='report':self.sock.sendto(json.dumps(msg,separators=(',',':')).encode(),('127.0.0.1',49008))
            if kind=='replay':
                for name,q in self.samples.items():
                    q.clear()
                    self.cache.pop(('report',name),None)
            if kind=='report':self.samples[key].append(msg)
            self.cache[kind,key]=msg
            self.history.append(msg)
        return msg
hub=Hub()
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def reply(self,code,obj):
        data=json.dumps(obj,allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.path.startswith('/v1/vision'):
            vision=hub.vision
            if vision is None:return self.reply(503,{'error':'vision is disabled'})
            if self.path.partition('?')[0].endswith('.raw') or self.path.partition('?')[0]=='/v1/vision/calibration':
                from frame_api import serve
                return serve(self,vision)
            if self.path=='/v1/vision':return self.reply(200,vision.snapshot())
            if self.path=='/v1/vision/alerts':
                with vision.lock:events=list(vision.events)
                return self.reply(200,{'events':events})
            key=self.path.removeprefix('/v1/vision/').removesuffix('.png')
            if self.path==f'/v1/vision/{key}.png' and key in cameras|{'atlas'}:
                if not hub.encoding.acquire(blocking=False):return self.reply(429,{'error':'encoding busy'})
                try:
                    with vision.lock:
                        image=vision.image
                        meta=vision.latest
                        running=vision.status=='running'
                    if not running or image is None or time.perf_counter()-meta['captured']>1:
                        return self.reply(503,{'error':'no fresh image'})
                    if key!='atlas':
                        e=meta['edge']
                        y,x=divmod(int(key[-1]),3)
                        image=image[y*e:(y+1)*e,x*e:(x+1)*e]
                    import cv2
                    ok,data=cv2.imencode('.png',image,[cv2.IMWRITE_PNG_COMPRESSION,1])
                    if not ok:return self.reply(500,{'error':'encoding failed'})
                    self.send_response(200)
                    self.send_header('Content-Type','image/png')
                    self.send_header('Cache-Control','no-store')
                    self.send_header('X-Optics-Frame',str(meta['frame']))
                    if meta['t'] is not None:self.send_header('X-Optics-Time',str(meta['t']))
                    self.send_header('Content-Length',str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                finally:hub.encoding.release()
        if self.path=='/v1/observed':
            try:state=hub.observe()
            except (OSError,TypeError,KeyError,ValueError):
                return self.reply(503,{'error':'no valid Unreal scene response'})
            return self.reply(200,state)
        if self.path=='/v1/state':
            with hub.lock:state=list(hub.cache.values())
            return self.reply(200,{'last_received':state})
        if self.path=='/v1/rig':return self.reply(200,read('rig.json'))
        if self.path=='/v1/fleet':return self.reply(200,read('scene.json'))
        if self.path=='/v1/circuits':return self.reply(200,read('circuits.json'))
        self.reply(404,{'error':'unknown path'})
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=4096 or self.headers.get_content_type()!='application/json':
                self.close_connection=True
                return self.reply(400,{'error':'expected application/json up to 4096 bytes'})
            obj=json.loads(self.rfile.read(n))
            if self.path=='/v1/vision/reacquire':
                if hub.vision is None:return self.reply(503,{'error':'vision is disabled'})
                if not isinstance(obj,dict) or set(obj)!={'epoch'}:raise ValueError('expected epoch')
                return self.reply(202,hub.vision.reacquire(obj['epoch']))
            ver,kind,key=self.path.strip('/').split('/')
            if ver!='v1':raise ValueError('version')
            self.reply(202,hub.push(kind,key,obj))
        except (ValueError,TypeError,RecursionError) as e:self.reply(400,{'error':str(e)})
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stream-pid',type=int,help='PID printed by the local Unreal stream')
    parser.add_argument('--history-stride',type=int,choices=[1,2,3],default=1)
    parser.add_argument('--clock',choices=['scene','capture','poses'],default='scene')
    parser.add_argument('--paired-motion',action='store_true',help='Allow calibrated cross-lens support for faint persistent motion')
    args=parser.parse_args()
    if args.paired_motion and args.history_stride!=1:parser.error('paired motion needs unit history stride')
    with ThreadingHTTPServer(('127.0.0.1',49009),Handler) as server:
        if args.stream_pid is not None:
            from live_vision import Vision
            hub.vision=Vision(hub,fleet,args.clock,history_stride=args.history_stride,paired_motion=args.paired_motion)
            hub.vision.start(args.stream_pid)
        try:
            print('KDAB optics http://127.0.0.1:49009/v1/state',flush=True)
            server.serve_forever()
        finally:
            if hub.vision:hub.vision.close()
