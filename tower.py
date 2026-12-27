"""Interactive MicaPlex tower. Only the local Unreal game process renders the view."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np

import bridge
from airwatch.tower import PairedFrames,Recognition,compose,display
from optics import lens_from_record
from preview_credits import Footer
import studio_profile
import weather_studio as studio
import tower_weather as sky

ROOT = Path(__file__).resolve().parent
WINDOW = 'KDAB  /  MicaPlex tower'
HEADER = 45


class Clip:
    """Bounded local demonstration. Hold the preceding image across missing slots."""
    def __init__(self,path):
        self.path = path
        self.packets = []
        self.bytes = self.holds = 0

    def add(self,pixels,elapsed):
        if not math.isfinite(elapsed) or not 0.<=elapsed<=29.:
            raise ValueError('Demo clock discontinuity')
        slot = int(elapsed*30)
        if slot<len(self.packets):
            return
        ok,data = cv2.imencode('.jpg',pixels,[cv2.IMWRITE_JPEG_QUALITY,93])
        if not ok or self.bytes+data.nbytes>192*1024**2:
            raise RuntimeError('Preview exceeded its memory budget')
        self.bytes += data.nbytes
        while len(self.packets)<slot:
            self.packets.append(self.packets[-1] if self.packets else data)
            self.holds += 1
        self.packets.append(data)

    def close(self):
        if not self.packets:
            raise RuntimeError('No images received')
        cmd = ['ffmpeg','-v','error','-n','-f','image2pipe','-framerate','30','-vcodec','mjpeg',
               '-i','pipe:0','-an','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264',
               '-threads','3','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',
               '-movflags','+faststart',str(self.path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as job:
            for packet in self.packets:
                job.stdin.write(packet)
            job.stdin.close()
            if job.wait(timeout=60):
                raise RuntimeError('Video encoding failed')
        print('Encoded frames',len(self.packets),'held',self.holds)


def passes():
    """The director knows the circuit schedule. The recognition module does not."""
    with (ROOT/'docs/metrics/runway_arc.csv').open(encoding='utf-8-sig') as f:
        table = {(r['actor'],r['kind']):r for r in csv.DictReader(f)}
    circuits = bridge.read('circuits.json')['tracks']
    order = ('A320neo','DA62','B739','C172P','DA42')
    shots = []
    for i in range(10):
        key = order[i%5]
        phase = 'landing' if i%2 else 'departure'
        row = table[key,phase]
        shots.append(dict(phase=phase,runway=circuits[key]['runway'],start=float(row['center_s'])-9.,
                          heading=float(row['yaw']),pitch=float(row['pitch']),field=float(row['primary'])))
    return shots


def wrap(angle):
    return (angle+180.)%360.-180.


class Director:
    def __init__(self,hub,weather,auto=True,profile=None):
        self.hub = hub
        self.rig = bridge.read('rig.json')
        self.program = passes()
        self.index = -1
        self.weather = weather
        self.profile = profile
        self.lut = None
        self.panel = None
        self.environment_epoch = 0
        self.auto = auto
        self.detail = False
        self.labels = True
        self.drag = None
        self.view = None
        self.pending = False
        self.last_stamp = 0.
        self.rate = 1.
        self.ready = False

    def stamp(self):
        self.last_stamp = max(time.time(),self.last_stamp+.00001)
        return self.last_stamp

    def pose(self,i,heading,pitch):
        # Identical optical centres make ray projection independent of unknown depth.
        return dict(kind='camera',id=f'cam{i}',forward=.12,right=0.,
                    up=6.-self.rig['mast_m'],heading=wrap(heading),pitch=pitch,roll=0.)

    def point(self,items):
        self.hub.push('poses','scene',dict(t=self.stamp(),items=items))

    def replay(self,seconds,rate):
        self.rate = rate
        self.seek = self.stamp()
        self.hub.push('replay','fleet',dict(t=self.seek,seconds=seconds,rate=rate))

    def environment(self):
        local = {'fog_density':.0028} if not studio.use_realistic and self.weather=='scattered' else {}
        packets = (sky.packets(self.profile) if self.profile else
                   studio.config(preset=self.weather,hour=19.,field=42.,**local))
        self.lut = sky.response(self.profile)
        self.environment_epoch += 1
        self.stamps = []
        for kind,key,data in packets[:3]:
            stamp = self.stamp()
            self.stamps.append(stamp)
            self.hub.push(kind,key,dict(t=stamp,**data))
        self.ev = packets[3][2]['ev']
        for i,width in enumerate((self.shot['field'],self.fov)):
            self.hub.push('lens',f'cam{i}',dict(t=self.stamp(),ev=self.ev,fov=width))
            self.hub.push('format',f'cam{i}',dict(t=self.stamp(),projection=1,fit=1,
                                                 aspect=16./9.,fov=width))
        self.weather_stamp = self.hub.cache['weather','site']['t']

    def select(self,index):
        self.index = index%len(self.program)
        self.shot = self.program[self.index]
        self.drag = None
        self.heading,self.pitch,self.fov = self.shot['heading'],self.shot['pitch'],24.
        self.pending = False
        self.ready = False
        self.view = None
        self.replay(self.shot['start'],0.)
        self.point([self.pose(i,self.heading,self.pitch) for i in range(2)])
        self.environment()

    def resume_if_ready(self,m):
        if abs(m.get('seek_stamp',-1)-self.seek)>.001 or not m.get('settled'):
            return False
        if m.get('weather',{}).get('t',-1)<self.weather_stamp-.001:
            return False
        if self.profile and not sky.acknowledged(self.profile,m,self.stamps):
            return False
        if not m.get('hybrid_ready',True) or not m.get('site_settled',True):
            return False
        if any(m['cameras'].get(k,{}).get('projection')!=1 for k in ('cam0','cam1')):
            return False
        if not self.ready:
            self.ready = True
            self.replay(self.shot['start'],1.)
            return False
        if self.panel is None and self.auto and self.rate and m['time_s']>=self.shot['start']+18.:
            self.select(self.index+1)
            return False
        return True

    def mouse(self,event,x,y,flags,_):
        if self.panel:
            self.panel.mouse(event,x,y,flags)
            return
        lens = self.view
        if self.detail or lens is None:
            return
        y -= HEADER
        if event==cv2.EVENT_LBUTTONUP:
            self.drag = None
            return
        if not (0<=x<lens.w and 0<=y<lens.h):
            return
        if event==cv2.EVENT_LBUTTONDOWN:
            self.drag = (x,y,self.heading,self.pitch,lens.f)
        if event==cv2.EVENT_MOUSEMOVE and self.drag and flags & cv2.EVENT_FLAG_LBUTTON:
            x0,y0,az,el,f = self.drag
            self.heading = wrap(az-math.degrees(math.atan2(x-x0,f)))
            self.pitch = max(-85.,min(85.,el+math.degrees(math.atan2(y-y0,f))))
            self.pending = True
        if event==cv2.EVENT_MOUSEWHEEL:
            delta = ((flags>>16)+32768)%65536-32768
            self.fov = max(4.,min(78.,self.fov*(.8 if delta>0 else 1.25)))
            self.pending = True
        if event==cv2.EVENT_RBUTTONDOWN:
            if self.labels and x>=lens.w*2//3-18 and y>=lens.h*2//3-42:
                return
            ray,ok = lens.rays([x,y])
            if ok:
                heading = math.degrees(math.atan2(ray[0],ray[1]))-self.rig['heading_deg']
                pitch = math.degrees(math.atan2(ray[2],math.hypot(*ray[:2])))
                self.point([self.pose(0,heading,pitch)])
                self.auto = False

    def flush(self):
        if self.pending:
            self.point([self.pose(1,self.heading,self.pitch)])
            self.hub.push('lens','cam1',dict(t=self.stamp(),fov=self.fov,ev=self.ev))
            self.pending = False
            self.auto = False

    def key(self,key,meta):
        if self.panel:
            if key in (27,ord('c')):
                self.panel = None
            elif key in (10,13):
                self.profile = self.panel.data
                self.weather = self.profile['preset']
                self.panel = None
                self.environment()
            elif key==ord('q'):
                return False
            else:
                self.panel.key(key)
            return True
        if key in (27,ord('q')):
            return False
        if key==ord('n'):
            self.select(self.index+1)
        elif key==ord('r'):
            self.select(self.index)
        elif key==ord('a'):
            self.auto = not self.auto
        elif key==ord('d'):
            self.detail = not self.detail
            self.drag = None
        elif key==ord('l'):
            self.labels = not self.labels
        elif key==32 and self.ready:
            self.replay(meta['time_s'],0. if self.rate else 1.)
        elif key==ord('c'):
            self.drag = None
            self.panel = sky.Panel(self.profile or sky.recipe('three-decks'))
        elif key in (ord('['),ord(']')):
            if not self.profile:
                self.profile = sky.recipe('three-decks')
            self.profile['minute'] = (self.profile['minute']+(15 if key==ord(']') else -15))%1440
            self.environment()
        elif key==ord('w'):
            self.profile = None
            choices = list(studio.presets)
            self.weather = choices[(choices.index(self.weather)+1)%len(choices)]
            self.environment()
        return True


class Tower:
    def __init__(self,model):
        self.tracker = Recognition(model)
        self.footer = Footer()

    def flags(self,args):
        items = ['-OpticsActive=2','-OpticsPlates=2','-OpticsDense','-OpticsFleetAA',
                 '-OpticsFinish','-OpticsContact','-OpticsFanFinish','-OpticsIntegratedSun']
        if not args.hybrid:
            items.extend(['-OpticsDiffuse','-OpticsDropMS=2'])
        if args.hybrid:
            items += ['-OpticsCrown','-OpticsCopse','-OpticsLeaf=2',*studio_profile.renderer(args)]
        return list(dict.fromkeys(items))

    def capture(self,sub,args):
        d = Director(bridge.hub,args.preset,not args.manual,args.profile)
        previous_epoch = -1
        d.select(0)
        for i in range(2):
            d.hub.push('response',f'cam{i}',dict(t=d.stamp(),**studio_profile.camera_response(True)))
        if not args.check:
            cv2.namedWindow(WINDOW,cv2.WINDOW_NORMAL|cv2.WINDOW_KEEPRATIO)
            cv2.resizeWindow(WINDOW,1280,835)
            cv2.setMouseCallback(WINDOW,d.mouse)
        start = last = time.monotonic()
        counts = Counter()
        total = 0
        fps = 0.
        rates = []
        saved = False
        clip = self.clip = Clip(args.clip) if args.clip else None
        pipeline = PairedFrames(self.tracker,args.pipeline)
        moved = False
        print('MicaPlex tower  |  '+self.tracker.name+'  |  loading local scene',flush=True)
        try:
            while time.monotonic()-start<args.seconds+(args.warmup if args.hybrid else 0):
                try:
                    frame = sub.read(.35,top_pair_only=True)
                except TimeoutError:
                    if not args.check and (cv2.waitKey(1)&255 in (27,ord('q')) or
                                           cv2.getWindowProperty(WINDOW,cv2.WND_PROP_VISIBLE)<1):
                        break
                    continue
                m = frame.meta
                if m.get('rejected'):
                    raise RuntimeError('Unreal rejected a tower control packet.')
                if d.environment_epoch!=previous_epoch:
                    pipeline.reset()
                    previous_epoch = d.environment_epoch
                if not d.resume_if_ready(m):
                    pipeline.reset()
                    if args.check:
                        if total==0 and time.monotonic()-start>15:
                            raise RuntimeError('View not ready. Check renderer and camera settings.')
                        continue
                    view = np.full((800,1280,3),(30,24,16),np.uint8)
                    cv2.putText(view,'Loading runway view ...',(450,395),cv2.FONT_HERSHEY_SIMPLEX,
                                .85,(230,237,242),1,cv2.LINE_AA)
                else:
                    primary,panorama = (sky.apply_response(eye,d.lut) for eye in tower_eyes(frame))
                    ready = pipeline.push(m,primary,panorama)
                    if ready is None:
                        continue
                    m,primary,panorama,rows,cost = ready
                    now = time.monotonic()
                    if total and now>last:
                        fps = .92*fps+.08/(now-last) if fps else 1/(now-last)
                    last = now
                    detail,wide = (lens_from_record(m,j,True) for j in (0,1))
                    d.view = wide
                    elapsed = m['time_s']-d.shot['start']
                    if clip:
                        d.detail = elapsed>4.5
                        if d.index==0 and 1.5<elapsed<3.5:
                            d.heading = d.shot['heading']+1.6*math.sin(math.pi*(elapsed-1.5)/2)
                            d.point([d.pose(1,d.heading,d.pitch)])
                    if args.check and d.index==0:
                        actual = math.degrees(math.atan2(*wide.R[0,:2]))-d.rig['heading_deg']
                        moved = moved or abs(wrap(actual-d.shot['heading']))>1.
                    combined = compose(primary,panorama,detail,wide,rows,d.detail,d.labels)
                    view = display(combined,detail if d.detail else wide,d.shot['phase'],
                                   d.shot['runway'],self.tracker.name,d.rate,fps,d.auto,d.detail,d.labels)
                    counts.update(r['model'] for r in rows if r['model'])
                    total += 1
                    rates.append((now,cost))
                    if args.check:
                        if clip:
                            clip.add(self.footer.apply(view,m),max(0.,elapsed)+16*d.index)
                            if elapsed>=16. and d.index==0:
                                d.select(1)
                            elif elapsed>=12. and d.index==1:
                                break
                            continue
                        if not saved and counts and args.sample:
                            with args.sample.open('xb') as f:
                                f.write(cv2.imencode('.png',self.footer.apply(view,m))[1].tobytes())
                            saved = True
                        if total==45:
                            # Real pan while the classifier must remain in its original epoch.
                            d.heading += 5.
                            d.pending = True
                            d.flush()
                        if total==90:
                            d.select(1)
                        if total>=180:
                            break
                        continue
                if d.panel:
                    d.panel.draw(view)
                cv2.imshow(WINDOW,self.footer.apply(view,m))
                key = cv2.waitKey(1)&255
                d.flush()
                if not d.key(key,m) or cv2.getWindowProperty(WINDOW,cv2.WND_PROP_VISIBLE)<1:
                    break
        finally:
            pipeline.close()
            if not args.check:
                cv2.destroyAllWindows()
            print(json.dumps(dict(frames=total,epochs=self.tracker.epochs,types=counts,
                  delivered_hz=round((total-1)/max(.001,rates[-1][0]-rates[0][0]),2) if total>1 else 0,
                  median_inference_ms=round(float(np.median([v for _,v in rates])),2) if total else None)))
        if args.check and (total<180 or not counts or not moved or d.index!=1):
            raise RuntimeError('Check the rendered frame count, camera pan, replay and classifications.')


def tower_eyes(frame):
    """Read centered apertures from just the two copied square tiles."""
    edge = frame.meta['edge']
    if frame.bgr.shape!=(edge,2*edge,3):
        raise ValueError('tower requires two adjacent sensor tiles')
    for i in range(2):
        height = frame.meta['cameras'][f'cam{i}'].get('height',edge)
        if not 0<height<=edge:
            raise ValueError('invalid sensor height')
        y = (edge-height)//2
        yield frame.bgr[y:y+height,i*edge:(i+1)*edge]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hybrid',action='store_true',help='Use Cesium ion quota for the surrounding city')
    p.add_argument('--manual',action='store_true',help='Run the continuous fleet without automatic cuts')
    p.add_argument('--pipeline',action='store_true',help='Overlap inference with display. Adds one frame of preview delay.')
    p.add_argument('--model',choices=('auto','bundled','guarded'),default='auto')
    p.add_argument('--preset',choices=studio.presets,default='scattered')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--sky',choices=sky.SKIES,help='Layered cloud and lighting profile')
    group.add_argument('--sky-file',type=Path,help='Saved local sky JSON')
    p.add_argument('--preview-sky',action='store_true',help='Print effective sky settings and exit without Unreal')
    p.add_argument('--seconds',type=int,default=3600)
    p.add_argument('--check',action='store_true',help='Exercise both lenses offscreen, then exit')
    p.add_argument('--sample',type=Path,help='Optional new PNG path for an offline check')
    p.add_argument('--clip',type=Path,help='New MP4 path for the extended offscreen demonstration')
    args = p.parse_args()
    args.profile = sky.load(args.sky_file) if args.sky_file else sky.recipe(args.sky) if args.sky else None
    if args.profile:
        args.preset = args.profile['preset']
    if args.preview_sky:
        studio.use_realistic = args.hybrid
        settings = args.profile or sky.recipe('three-decks')
        print(json.dumps(dict(profile=settings,packets=sky.packets(settings)[:4]),indent=2))
        return
    if not 20<=args.seconds<=30000 or (args.check and args.hybrid):
        p.error('Choose 20 to 30000 seconds. Checks use local scenery only.')
    if args.sample and (not args.check or args.sample.suffix.lower()!='.png' or args.sample.exists()):
        p.error('Use a new .png path with --check')
    if args.clip and (not args.check or args.sample or args.clip.suffix.lower()!='.mp4'
                      or args.clip.exists() or args.seconds<60):
        p.error('Use --check --clip with a new .mp4 path, no --sample and at least 60 seconds')
    if args.check:
        args.seconds = min(args.seconds,120)
    vars(args).update(mode='view',edge=1280,cube=1024,grid=2,hz=40,cap=60,field=24.,
                      low_lag=True,detail=True,subject=None,active=2,refined=args.hybrid,
                      horizon=False,light_check=False,city_error=16.,warmup=600,start=passes()[0]['start'])
    cv2.setNumThreads(2)
    bridge.limits['fov'] = (4,240)
    studio.use_realistic = args.hybrid
    tower = Tower(args.model)
    studio.run(args,tower)
    if tower.clip:
        tower.clip.close()


if __name__=='__main__':
    main()
