"""Stationary image-only tracker and synchronized projection into a movable view."""
from time import perf_counter
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from optics import lens_from_record
from .infer import Network
from .reserve_protocol import ROOT, NETWORKS, options
from .run import Analyzer, calibration_key


class Recognition:
    def __init__(self,profile='auto'):
        paths = [ROOT/name for name in NETWORKS]
        available = all(p.is_file() for p in paths)
        if profile=='guarded' and not available:
            raise FileNotFoundError('Guarded weights missing. Use --model auto for the bundled classifier.')
        self.guarded = available and profile!='bundled'
        self.name = 'Guarded 811' if self.guarded else 'Silhouette'
        self.net = Network(paths[0] if self.guarded else None)
        self.settings = {}
        if self.guarded:
            self.settings = dict(options('guarded'),segment=paths[1],outline=paths[2],pair=paths[3:])
        self.reset()
        self.epochs = 0

    def reset(self):
        self.engine = self.key = self.last = None
        self.rows = []
        self.cost = 0.

    def prepare(self,meta):
        """Load a calibrated analyzer before playback without ingesting pixels."""
        if 'aircraft' in meta or 'poses' in meta:
            raise ValueError('The tower requires a stream without ground truth.')
        if not meta['settled'] or not meta.get('hybrid_ready',True):
            self.reset()
            return False
        # Only changes to the recognition lens invalidate its image history.
        key = calibration_key(dict(meta,cameras={'cam0':meta['cameras']['cam0']}))
        t = float(meta['time_s'])
        if self.key!=key or self.engine is None or (self.last is not None and
                                                  (t<self.last or t-self.last>.45)):
            self.reset()
            self.engine = Analyzer({0:lens_from_record(meta,0,True)},self.net,**self.settings)
            self.key = key
            self.epochs += 1
        return True

    def step(self,meta,image):
        if not self.prepare(meta):
            return []
        t = float(meta['time_s'])
        if t!=self.last:
            start = perf_counter()
            self.rows = self.engine.step({0:image},t)
            self.cost = 1000.*(perf_counter()-start)
            self.last = t
        return self.rows


class PairedFrames:
    """At most one in-flight inference. Keep labels and both images together."""
    def __init__(self,tracker,pipeline):
        self.tracker = tracker
        self.worker = ThreadPoolExecutor(1) if pipeline else None
        self.pending = None

    def process(self,meta,primary,panorama):
        rows = self.tracker.step(meta,primary)
        # The next call can update mutable tracker state during annotation.
        frozen = [dict(center_px=tuple(r['center_px']),width_px=r['width_px'],
                       height_px=r['height_px'],model=r['model'],track=r['track']) for r in rows]
        return meta,primary,panorama,frozen,self.tracker.cost

    def push(self,meta,primary,panorama):
        if self.worker is None:
            return self.process(meta,primary,panorama)
        previous = self.drain()
        if previous is not None and (previous[0]['seek_stamp']!=meta['seek_stamp'] or
                                     previous[0]['time_s']>meta['time_s']):
            self.tracker.reset()
            previous = None
        self.pending = self.worker.submit(self.process,meta,primary,panorama)
        return previous

    def drain(self):
        pending,self.pending = self.pending,None
        return pending.result() if pending is not None else None

    def reset(self):
        self.drain()
        self.tracker.reset()

    def close(self):
        if self.worker is not None:
            self.worker.shutdown(wait=True)
        self.drain()


def project(detail,wide,points):
    """Reproject rays directly, never using an assumed aircraft distance."""
    if np.linalg.norm(detail.eye-wide.eye)>.001:
        raise ValueError('The detail and panoramic lenses must share an optical centre.')
    rays,inside = detail.rays(points)
    xy,visible = wide.project(wide.eye+rays)
    return xy,inside & visible


def corners(x0,y0,x1,y1):
    return np.array([[x0,y0],[x1,y0],[x1,y1],[x0,y1]],float)


def text(img,caption,x,y,color=(238,243,245),scale=.52):
    cv2.putText(img,caption,(x,y),cv2.FONT_HERSHEY_SIMPLEX,scale,color,1,cv2.LINE_AA)


MINT = (169,235,88)
GOLD = (89,193,250)
INK = (30,24,16)


def annotation(img,points,row):
    h,w = img.shape[:2]
    x,y = np.rint(points.mean(axis=0)).astype(int)
    if not (0<=x<w and 0<=y<h):
        return
    dx,dy = np.maximum([12,8],np.ceil(np.ptp(points,axis=0)*.53).astype(int))
    color = MINT if row['model'] else GOLD
    for sx in (-1,1):
        for sy in (-1,1):
            a,b = x+sx*dx,y+sy*dy
            cv2.line(img,(a,b),(a-9*sx,b),color,2,cv2.LINE_AA)
            cv2.line(img,(a,b),(a,b-sy*7),color,2,cv2.LINE_AA)
    label = '%s   /   %02d'%(row['model'] or 'Unresolved',row['track'])
    width = cv2.getTextSize(label,cv2.FONT_HERSHEY_SIMPLEX,.53,1)[0][0]+18
    start = max(0,min(x-dx,w-width))
    baseline = max(20,min(h-8,y-dy-12 if y-dy>=32 else y+dy+25))
    cv2.rectangle(img,(start,baseline-18),(start+width,baseline+6),INK,-1)
    text(img,label,start+9,baseline,color,.53)


def compose(primary,panorama,detail,wide,rows,zoomed=False,labels=True):
    """Draw only current image observations. Keep the two source images intact."""
    main = (primary if zoomed else panorama).copy()
    if not labels:
        return main
    if not zoomed:
        rect = corners(1,1,detail.w-2,detail.h-2)
        xy,ok = project(detail,wide,rect)
        if ok.all():
            cv2.polylines(main,[np.rint(xy).astype(np.int32)],True,(240,219,156),1,cv2.LINE_AA)
    if not zoomed:
        h,w = main.shape[:2]
        iw,ih = w//3,h//3
        inset = cv2.resize(primary,(iw,ih),interpolation=cv2.INTER_AREA)
    for row in rows:
        x,y = row['center_px']
        a,b = row['width_px']/2,row['height_px']/2
        box = corners(x-a,y-b,x+a,y+b)
        if zoomed:
            annotation(main,box,row)
        else:
            annotation(inset,(box+.5)*[iw/detail.w,ih/detail.h]-.5,row)
            xy,ok = project(detail,wide,box)
            if ok.all():
                annotation(main,xy,row)
    if not zoomed:
        left,top = w-iw-16,h-ih-16
        cv2.rectangle(main,(left-2,top-26),(left+iw+1,top+ih+1),INK,-1)
        text(main,'DETAIL   /   %.1f DEG'%detail.spec['fov'],left+8,top-8,MINT,.44)
        main[top:top+ih,left:left+iw] = inset
    return main


def display(img,lens,phase,runway,model,rate,fps,auto,zoomed,labels):
    heading = np.degrees(np.arctan2(*lens.R[0,:2]))%360
    width = img.shape[1]
    top = np.full((45,width,3),INK,np.uint8)
    bottom = np.full((38,width,3),INK,np.uint8)
    text(top,'KDAB   /   MICAPLEX',18,29,MINT,.6)
    text(top,f'{phase.upper()}    RWY {runway}',248,29)
    text(top,'DETAIL' if zoomed else 'FREE LOOK',475,29,GOLD)
    text(top,'%03d deg    %.1f deg FOV'%(round(heading)%360,lens.spec['fov']),615,29)
    text(top,('PAUSED' if not rate else f'{fps:.0f} FPS')+'    /    '+(model if labels else 'Labels off'),width-256,29)
    help_line = ('D  Return to free look' if zoomed else 'Drag  Pan     Wheel  Zoom     Right click  Aim detector     D  Detail')
    text(bottom,help_line,18,25,scale=.48)
    text(bottom,'N Next   A Auto '+('on' if auto else 'off')+'   Space Pause   C Sky   W Presets   L Labels   Esc Exit',width-658,25,scale=.45)
    return cv2.vconcat([top,img,bottom])
