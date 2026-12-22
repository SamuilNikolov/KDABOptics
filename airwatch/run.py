"""Replay calibrated recordings, read an OpenCV camera or subscribe to Windows Unreal."""
import argparse
import csv
from collections import deque
from contextlib import nullcontext
import json
from pathlib import Path
import socket
import sys
from time import perf_counter, time

import cv2
import numpy as np

from optics import lens_from_record
from .compare import Compare, Reports
from .infer import DetailDetector, Tracker, Network, refine_anchors
from .images import SWEEPS
from .geometry import describe
from .recordings import Recording, read, prefetch_one
from .wide import Ring
from .refine import Refiner
from .shape import Shape,PairedShape,CROP_MODES,motion_option
from .recheck import recover,Rechecked,confirm,ClutterCheck,StartupMargin,Retention,SustainedMargin,check_frame,check_floor
from .release import publication_options,ReleaseGuard,OutlineCoverage,MotionSupport,interior,request_backup
from .release import needs_confirmation,geometry_only,guard_demand


class _Evidence:
    """Per-branch causal state. Neither path can warm the other path's history."""
    def __init__(self,shape,scale,startup,retain,sustain,clutter,release,coverage):
        self.shape = shape
        self.startup = StartupMargin() if startup else None
        self.retention = Retention() if retain else None
        self.sustain = SustainedMargin() if sustain else None
        self.clutter = ClutterCheck(scale) if clutter else None
        self.release = ReleaseGuard(release) if release else None
        self.coverage = OutlineCoverage(coverage) if coverage is not None else None
        self.hits = {}


class Analyzer:
    """One stationary calibration epoch. Only images, camera calibration and time enter."""
    def __init__(self, lenses, net=None, runway=None, method='silhouette',normalize=False,
                 segment=None,outline=None,sweep='basic',crop_mode='native',history_s=1.2,*,pair=None,
                 recheck=False,confirmations=0,clutter_check=False,reference_gates=False,reference_sweep=False,
                 startup_margin=False,retain=False,bridge_gaps=False,sustain=False,retry_gap=False,
                 motion_scale=None,half_detail=False,anchor_mode=None,outline_sampling=None,release_policy=None,
                 frame_margin=None,min_msl_m=None,outline_coverage=None,residual_fallback=False,
                 selective_fallback=False,motion_support=None,demand_fallback=False,guard_demand=False):
        self.lenses = lenses
        self.runway = runway
        self.ring = len(lenses)>1
        if motion_support is not None and (self.ring or not clutter_check):
            raise ValueError('motion support requires a single detail camera with clutter checking')
        self.support = MotionSupport(motion_support) if motion_support is not None else None
        if frame_margin is not None and (self.ring or not 0<=frame_margin<=.5):
            raise ValueError('frame margin requires one detail aperture and a value in [0, 0.5]')
        self.frame_margin = frame_margin
        if min_msl_m is not None and (self.ring or not np.isfinite(min_msl_m)):
            raise ValueError('minimum MSL requires one detail aperture and a finite lower bound')
        self.min_msl_m = min_msl_m
        if outline_coverage is not None and (self.ring or method!='silhouette'):
            raise ValueError('outline coverage requires a single silhouette camera')
        if sweep=='slow_search' and (self.ring or method!='silhouette'):
            raise ValueError('slow_search needs a single silhouette detail camera')
        self.short_outline = sweep=='slow_search'
        fallback = sum(map(bool,(selective_fallback,residual_fallback,demand_fallback)))
        if fallback>1:
            raise ValueError('choose one motion fallback policy')
        self.demand = demand_fallback
        if guard_demand and not (demand_fallback and sustain):
            raise ValueError('guarding on-demand votes requires demand fallback and sustained margins')
        self.guard_demand = guard_demand
        self.selective = selective_fallback
        self.backup_samples = 0
        if fallback and (not self.short_outline or not pair):
            raise ValueError('residual fallback requires paired slow_search silhouettes')
        if anchor_mode is not None and (anchor_mode not in ('control','native') or self.ring or
                not normalize or sweep!='rank' or next(iter(lenses.values())).w<=1280):
            raise ValueError('anchor refinement requires normalized rank detection on a larger detail image')
        self.anchor_mode = anchor_mode
        self.refined_anchors = 0
        if outline_sampling is not None and (outline_sampling not in ('point','grid') or self.ring or
                not pair or not normalize or sweep!='rank' or next(iter(lenses.values())).w<=1280):
            raise ValueError('sensor outline sampling needs a normalized rank search and paired silhouettes')
        self.outline_sampling = outline_sampling
        if half_detail and (self.ring or normalize or reference_sweep or
                            next(iter(lenses.values())).w!=3840 or next(iter(lenses.values())).h!=2160):
            raise ValueError('half detail needs one native 3840 x 2160 camera without other resampling')
        if motion_scale is not None and (self.ring or method!='silhouette'):
            raise ValueError('independent motion normalization requires a single silhouette detail camera')
        if (bridge_gaps or retry_gap) and self.ring:
            raise ValueError('gap association requires a single camera')
        if startup_margin and (self.ring or method!='silhouette'):
            raise ValueError('startup margin requires a single silhouette detail camera')
        if release_policy and (not startup_margin or not pair or history_s<3.5):
            raise ValueError('release policies require startup margin and paired silhouettes with >=3.5 s history')
        if retain and (not startup_margin or not clutter_check or history_s<3.5 or confirmations):
            raise ValueError('retention needs startup margin, clutter check, >=3.5 s history and no hit gate')
        if sustain and not retain:
            raise ValueError('sustained margins require retention')
        self.recheck = recheck
        if clutter_check and (self.ring or method!='silhouette'):
            raise ValueError('clutter check requires a single silhouette detail lens')
        if (reference_gates or reference_sweep) and self.ring:
            raise ValueError('reference gates and sweeps require one detail camera')
        if reference_sweep and normalize:
            raise ValueError('reference sweep requires native images')
        self.gate_scale = 1280/next(iter(lenses.values())).w if reference_gates else 1.
        if not 0<=confirmations<=60 or (confirmations and (self.ring or method!='silhouette')):
            raise ValueError('use 0 to 60 confirmations on a single silhouette detail track')
        self.confirmations = confirmations
        if recheck and self.ring:
            raise ValueError('recheck requires a single detail lens')
        if pair and (self.ring or method!='silhouette' or len(pair)!=2):
            raise ValueError('pair requires a single detail lens and two secondary model files')
        if self.ring:
            self.search = Ring(lenses)
        else:
            self.lens = next(iter(lenses.values()))
            if self.lens.model!=1 or self.lens.spec['fov']>22:
                raise ValueError('Detail estimates require a rectilinear runway lens of 22 degrees or less')
            scale = .5 if half_detail else (1280/self.lens.w if normalize else 1.)
            self.search = DetailDetector(net,scale,sweep,
                                         reference_sweep=reference_sweep)
            self.tracker = Tracker(bridge_gaps=bridge_gaps,retry_gap=retry_gap)
            self.refiner = Refiner() if method=='jet-hog' else None
            if (segment or outline) and method!='silhouette':
                raise ValueError('foreground and outline candidates require silhouette mode')
            base = Path(__file__).parent
            classifier = 'shape.npy' if method=='ridge' else 'outline.onnx'
            self.shape = (Shape(segment or base/'mask.onnx',outline or base/classifier,crop_mode,history_s,
                                motion_scale=motion_scale)
                          if method in ('silhouette','ridge') else None)
            if pair:
                self.shape = PairedShape(self.shape,*pair)
            if method not in ('silhouette','ridge','cnn','jet-hog'):
                raise ValueError('unknown type method')
            gates = (self.gate_scale,startup_margin,retain,sustain,clutter_check,release_policy,outline_coverage)
            self.primary = _Evidence(self.shape,*gates)
            self.backup = _Evidence(self.shape.fork(),*gates) if fallback else None
        self.last = -np.inf

    def step(self, images, t):
        if t<=self.last or not np.isfinite(t):
            raise ValueError('expected increasing time in seconds')
        self.last = t
        for i,lens in self.lenses.items():
            if images[i].shape[:2]!=(lens.h,lens.w):
                raise ValueError('aperture and calibration disagree')
        if self.ring:
            return self.search.step(images,t)
        image = next(iter(images.values()))
        boxes = self.search.detect(image,t)
        tracks = self.tracker.step(t,boxes)
        if self.recheck:
            tracks.extend(recover(self.search,self.tracker,boxes,t))
        if self.anchor_mode:
            self.refined_anchors += refine_anchors(self.search,image,tracks,self.anchor_mode)
        planes = self.search.sweep.short_planes() if self.short_outline and tracks else self.search.planes
        result = self._classify(self.primary,image,planes,tracks,t)
        if self.demand:
            selected = {o['track'] for o in result if needs_confirmation(o,self.lens)}
            self.backup_samples += len(selected)
            active = [tr for tr in tracks if tr.ident in selected]
            fresh = self._describe(self.backup,image,self.search.planes,active,t)
            lookup = {o['track']:o for o in fresh}
            if lookup.keys()!=selected:
                raise ValueError('inconsistent backup geometry')
            other = [lookup[o['track']] if o['track'] in selected else geometry_only(o) for o in result]
            self._filter(self.backup,other,t,image)
            result = [interior(a,b,self.lens) if a['track'] in selected else a
                      for a,b in zip(result,other,strict=True)]
        elif self.backup is not None:
            selected = {o['track'] for o in result if request_backup(o,self.lens)} if self.selective else None
            self.backup_samples += len(tracks) if selected is None else len(selected)
            other = self._classify(self.backup,image,self.search.planes,tracks,t,selected)
            result = [interior(a,b,self.lens) for a,b in zip(result,other,strict=True)]
        if self.support:
            self.support.step(result,t)
        if self.guard_demand:
            result = [guard_demand(o) for o in result]
        return result

    def _classify(self,path,image,planes,tracks,t,selected=None):
        results = self._describe(path,image,planes,tracks,t,selected)
        self._filter(path,results,t,image)
        return results

    def _describe(self,path,image,planes,tracks,t,selected=None):
        if path.sustain:
            path.sustain.prune(t)
        sampling = dict(sensor=image,sampling=self.outline_sampling) if self.outline_sampling else {}
        obs = [describe(tr,self.lens,self.runway,shape_only=path.shape is not None,gate_scale=self.gate_scale,
                        retain=path.retention.eligible(tr.ident,t) if path.retention else None,
                        sustain=path.sustain.eligible(tr.ident,t,isinstance(tr.history[-1][1],Rechecked))
                        if path.sustain else None,
                        shape_result=path.shape.step(planes,t,tr,self.search.scale,**sampling)
                        if path.shape and (selected is None or tr.ident in selected) else None)
               for tr in tracks]
        if self.recheck:
            for tr,o in zip(tracks,obs):
                if o is not None:
                    o['rechecked'] = isinstance(tr.history[-1][1],Rechecked)
        return [o for o in obs if o is not None]

    def _filter(self,path,results,t,image):
        if path.clutter:
            path.clutter.step(results,t)
        if path.startup:
            path.startup.step(results,t,(tr.ident for tr in self.tracker.tracks))
        if path.retention:
            path.retention.prune(tr.ident for tr in self.tracker.tracks)
            for o in results:
                strong = None if o.get('retained') or o.get('sustained') else o['visual_model']
                path.retention.step(o,t,strong,self.gate_scale)
                if not o['visual_model']:
                    o.pop('retained',None)
                    o.pop('sustained',None)
                if path.sustain:
                    path.sustain.step(o,t,self.gate_scale)
        if self.confirmations:
            path.hits = {tr.ident:path.hits.get(tr.ident,0) for tr in self.tracker.tracks}
            for o in results:
                confirm(o,path.hits,self.confirmations)
        if path.shape and not path.shape.outline:
            for o in results:
                o['type_method'] = 'ridge'
        if self.refiner:
            self.refiner.identify(image,t,results)
        if path.release:
            path.release.step(results,t)
        if path.coverage:
            path.coverage.step(results,t)
        if self.min_msl_m is not None:
            for o in results:
                check_floor(o,self.min_msl_m)
        if self.frame_margin is not None:
            for o in results:
                check_frame(o,self.lens.w,self.lens.h,self.frame_margin)


def saved(path,decoder_threads=None):
    rec = Recording(path)
    last = -np.inf
    frames = rec.frames() if decoder_threads is None else rec.frames(decoder_threads=decoder_threads)
    for i,frame in frames:
        if rec.times[i]<=last:
            continue
        last = rec.times[i]
        yield (i,rec.scene[i],last,rec.lenses,{j:rec.crop(frame,j) for j in rec.lenses})


def exposure_times(path):
    """One measured exposure time per decoded frame in presentation order."""
    stamps = []
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows = csv.reader(f,strict=True)
        if next(rows,None)!=['frame','exposure_s']:
            raise ValueError('expected frame,exposure_s header')
        for i,row in enumerate(rows):
            if len(row)!=2 or row[0]!=str(i):
                raise ValueError(f'expected exposure for decoded frame {i}')
            t = float(row[1])
            if not np.isfinite(t) or (stamps and t<=stamps[-1]):
                raise ValueError(f'invalid or non-increasing exposure time at frame {i}')
            stamps.append(t)
    if not stamps:
        raise ValueError('empty exposure timeline')
    return stamps


def external(source,calibration,start,timeline=None):
    spec = read(calibration)
    lens = lens_from_record(spec,0,True)
    lenses = {0:lens}
    live = source.isdecimal()
    if timeline is not None and (live or start!=0):
        raise ValueError('an exposure timeline requires a video file and replaces --start')
    stamps = exposure_times(timeline) if timeline is not None else None
    cap = cv2.VideoCapture(int(source) if live else source)
    if not cap.isOpened():
        raise OSError(source)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if stamps is None and not live and not fps>0:
            raise ValueError('video must declare a constant frame rate')
        i = 0
        while True:
            ok,image = cap.read()
            if not ok:
                if stamps is not None and i!=len(stamps):
                    raise ValueError(f'decoded {i} frames for {len(stamps)} exposure times')
                break
            if stamps is not None:
                if i>=len(stamps):
                    raise ValueError(f'missing exposure time for frame {i}')
                stamp = stamps[i]
            else:
                stamp = time() if live else start+i/fps
            yield i,stamp,stamp,lenses,{0:image}
            i+=1
    finally:
        cap.release()


def calibration_key(m):
    stable = {i:{k:v for k,v in c.items() if k not in ('noise_key','format_t')}
              for i,c in m['cameras'].items()}
    keys = ('edge','seek_stamp','weather','precipitation','grid','cube','shutter_ms','shutter_samples')
    return json.dumps([stable,*[m.get(k) for k in keys]],sort_keys=True)


def unreal(pid,ring,eye,clock='scene'):
    from stream import Subscriber
    with Subscriber(pid) as sub:
        prev,cfg,lenses = None,None,None
        while True:
            f = sub.read(30)
            m = f.meta
            if any(k in m for k in ('aircraft','poses')):
                raise ValueError('disable OpticsStreamTruth')
            if clock=='poses' and 'pose_time_s' not in m:
                raise ValueError('pose clock requires a coherent full-fleet pose packet')
            if not m['settled'] or not m.get('hybrid_ready',True):
                cfg = None
                continue
            spec = calibration_key(m)
            if spec != cfg or prev is not None and f.captured-prev>.45:
                cfg = spec
                lenses = {j:lens_from_record(m,j,True) for j in (range(6) if ring else [eye])}
            prev = f.captured
            images = {}
            for j,l in lenses.items():
                n = m['edge']
                left = j%3*n
                top = j//3*n+(n-l.h)//2-getattr(f,'row_offset',0)
                if top<0 or top+l.h>f.bgr.shape[0]:
                    raise ValueError('camera aperture extends beyond the supplied pixels')
                images[j] = f.bgr[top:top+l.h,left:left+l.w]
            yield f.serial, m['pose_time_s' if clock=='poses' else 'time_s'], f.captured, lenses, images


class LocalReports(Reports):
    """Bounded, read-only local input. Only bracketed samples are compared."""
    def __init__(self, port, max_gap):
        super().__init__(max_gap)
        self.sock = socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1',port))
        self.sock.setblocking(False)
        self.rejected = 0

    def poll(self):
        for _ in range(128):
            try:
                raw = self.sock.recv(4097)
            except BlockingIOError:
                break
            except OSError as err:
                if getattr(err,'winerror',None)!=10040:
                    raise
                self.rejected+=1
                continue
            try:
                if len(raw)>4096:
                    raise ValueError
                row = json.loads(raw)
                key = row['id']
                if key not in self.stamps and len(self.stamps)>=256:
                    raise ValueError
                self.add(row)
                if len(self.stamps[key])>512:
                    del self.stamps[key][:-512]
                    del self.points[key][:-512]
            except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
                self.rejected+=1


def emit(data,out,feed,compare,lens):
    if feed is not None:
        t = data['t']
        reports = feed.at(t)
        data['comparison'] = compare.step(t,data['observations'],reports,lens)
        matched = {r['report_id'] for r in data['comparison']}
        data['unassociated_reports'] = sorted(set(reports)-matched)
    print(json.dumps(data,allow_nan=False,separators=(',',':')),file=out,flush=True)


def run(args,out):
    cv2.setNumThreads(2)
    if args.recording:
        frames = saved(args.recording,getattr(args,'decoder_threads',None))
        if getattr(args,'prefetch',False):
            frames = prefetch_one(frames)
    elif args.source is not None:
        if not args.calibration:
            raise ValueError('--source needs --calibration')
        frames = external(args.source,args.calibration,args.start,getattr(args,'exposures',None))
    else:
        frames = unreal(args.pid,args.ring,args.eye,args.clock)
    feed = (Reports.load(args.reports,args.max_gap) if args.reports else
            LocalReports(args.report_port,args.max_gap) if args.report_port else None)
    current = net = None
    epoch = 0
    last = -np.inf
    pending = deque()
    delay = args.delay if isinstance(feed,LocalReports) else 0.
    count = 0
    try:
        for n,(serial,scene_t,stamp,lenses,images) in enumerate(frames):
            if n%args.stride:
                continue
            t = stamp if args.clock=='capture' else scene_t
            if current is not lenses or t<last or t-last>.45:
                while pending:
                    emit(pending.popleft(),out,feed,compare,getattr(engine,'lens',None))
                last = -np.inf
                epoch += 1
                current = lenses
                if len(lenses)!=1 and getattr(args,'grouped',False):
                    raise ValueError('--grouped requires a single detail camera')
                if len(lenses)==1 and net is None:
                    net = Network(args.weights,args.backend,grouped=getattr(args,'grouped',False))
                    print('Available session providers',net.providers,file=sys.stderr)
                engine = Analyzer(lenses,net,args.runway,args.method,args.normalize,
                                  args.segment,args.outline,args.sweep,args.crop_mode,args.history,
                                  pair=getattr(args,'pair',None),recheck=getattr(args,'recheck',False),
                                  confirmations=getattr(args,'confirmations',0),
                                  clutter_check=getattr(args,'clutter_check',False),
                                  startup_margin=getattr(args,'startup_margin',False),
                                  retain=getattr(args,'retain',False),
                                  sustain=getattr(args,'sustain',False),
                                  release_policy=getattr(args,'release_policy',None),
                                  frame_margin=getattr(args,'frame_margin',None),
                                  min_msl_m=getattr(args,'min_msl_m',None),
                                  outline_coverage=getattr(args,'outline_coverage',None),
                                  motion_support=getattr(args,'motion_support',None),
                                  residual_fallback=getattr(args,'residual_fallback',False),
                                  selective_fallback=getattr(args,'selective_fallback',False),
                                  demand_fallback=getattr(args,'demand_fallback',False),
                                  guard_demand=getattr(args,'guard_demand',False),
                                  motion_scale=getattr(args,'motion_scale',None),
                                    anchor_mode=getattr(args,'anchor_mode',None),
                                    outline_sampling=getattr(args,'outline_sampling',None),
                                  half_detail=getattr(args,'half_detail',False),
                                  reference_gates=getattr(args,'reference_gates',False),
                                  reference_sweep=getattr(args,'reference_sweep',False))
                compare = Compare(3.,1.6,.45) if engine.ring else Compare()
                if epoch>1 and isinstance(feed,LocalReports):
                    feed.stamps.clear()
                    feed.points.clear()
            if t==last:
                continue
            last = t
            start = perf_counter()
            obs = engine.step(images,t)
            elapsed = 1000*(perf_counter()-start)
            data = dict(serial=int(serial),epoch=epoch,t=float(t),capture_s=float(stamp),
                        compute_ms=round(elapsed,3),observations=obs)
            if isinstance(feed,LocalReports):
                feed.poll()
                data['rejected_packets'] = feed.rejected
            # Delay small observation records only. Never retain the video frames for reporting.
            pending.append(data)
            while pending and (stamp-pending[0]['capture_s']>=delay or len(pending)>256):
                emit(pending.popleft(),out,feed,compare,getattr(engine,'lens',None))
            count += 1
            if args.limit and count>=args.limit:
                break
        while pending:
            emit(pending.popleft(),out,feed,compare,getattr(engine,'lens',None))
    finally:
        frames.close()
        if isinstance(feed,LocalReports):
            feed.sock.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument('--recording',type=Path)
    src.add_argument('--pid',type=int)
    src.add_argument('--source',help='Camera number or video file matching a single calibrated sensor')
    p.add_argument('--calibration',type=Path)
    p.add_argument('--decoder-threads',type=int,choices=range(1,5),
                   help='bound the FFmpeg decoder pool for a saved --recording')
    p.add_argument('--prefetch',action='store_true',help='decode one saved frame ahead during inference')
    clock_origin = p.add_mutually_exclusive_group()
    clock_origin.add_argument('--start',type=float,default=0.)
    clock_origin.add_argument('--exposures',type=Path,help='CSV frame,exposure_s in report seconds for --source video')
    p.add_argument('--eye',type=int,choices=range(6),default=0)
    p.add_argument('--ring',action='store_true',help='Analyze all six Unreal sensors in search mode')
    p.add_argument('--runway',choices=['07L','07R'],help='Explicit centerline assumption for a narrow lens')
    p.add_argument('--weights',type=Path)
    p.add_argument('--grouped',action='store_true',help='blur detector windows as independent channels in a batch')
    p.add_argument('--segment',type=Path)
    p.add_argument('--outline',type=Path)
    p.add_argument('--pair',nargs=2,type=Path,metavar=('MASK','HEAD'),
                   help='average with a second native silhouette model before temporal filtering')
    p.add_argument('--sweep',choices=SWEEPS,default='basic')
    p.add_argument('--crop-mode',choices=CROP_MODES,default='native')
    p.add_argument('--history',type=float,default=1.2)
    p.add_argument('--recheck',action='store_true',help='search current pixels near unmatched detail tracks')
    p.add_argument('--confirmations',type=int,default=0,help='full-frame hits before accepting a silhouette type')
    p.add_argument('--clutter-check',action='store_true',help='require coherent movement and no strong overlap')
    p.add_argument('--startup-margin',action='store_true',help='require more evidence for the first 1.5 seconds')
    publication_options(p)
    p.add_argument('--retain',action='store_true',help='allow weaker current margins for recently confirmed tracks')
    p.add_argument('--sustain',action='store_true',help='also test sustained margins after three seconds')
    motion_option(p)
    p.add_argument('--reference-gates',action='store_true',help='scale minimum type width and motion to the sensor')
    p.add_argument('--reference-sweep',action='store_true',help='rank peaks at 1280 and classify native crops')
    p.add_argument('--normalize',action='store_true',help='Resample detail sweep to 1280 px width')
    p.add_argument('--anchor-mode',choices=('control','native'),
                   help='refine bearings with an extra batch after normalized rank detection')
    p.add_argument('--outline-sampling',choices=('point','grid'),
                   help='take paired silhouette crops from the original image after normalized rank detection')
    p.add_argument('--half-detail',action='store_true',help='Process one UHD aperture at 1920 x 1080 with native coordinate output')
    p.add_argument('--method',choices=['silhouette','ridge','cnn','jet-hog'],default='silhouette')
    p.add_argument('--backend',choices=['auto','cpu','opencv','coreml','cuda'],default='auto')
    p.add_argument('--stride',type=int,default=1)
    p.add_argument('--limit',type=int,default=0)
    p.add_argument('--output',type=Path)
    f = p.add_mutually_exclusive_group()
    f.add_argument('--reports',type=Path,help='Read time-aligned JSONL with id,t,lon,lat,h')
    f.add_argument('--report-port',type=int,help='Read loopback UDP reports on this port')
    p.add_argument('--max-gap',type=float,default=.5)
    p.add_argument('--delay',type=float,default=.25,help='Buffer UDP comparison by this many capture seconds')
    p.add_argument('--clock',choices=['scene','capture','poses'],default='scene')
    args = p.parse_args()
    if args.grouped and args.ring:
        p.error('--grouped requires single-camera detail analysis')
    if args.frame_margin is not None and (args.ring or not 0<=args.frame_margin<=.5):
        p.error('--frame-margin needs one detail camera and a value from 0 to 0.5')
    if args.min_msl_m is not None and (args.ring or not np.isfinite(args.min_msl_m)):
        p.error('--min-msl-m needs one detail camera and a finite elevation')
    if args.outline_coverage is not None and (args.ring or args.method!='silhouette' or not 0<args.outline_coverage<=1):
        p.error('--outline-coverage requires one silhouette camera and a fraction in (0, 1]')
    if args.guard_demand and not (args.demand_fallback and args.sustain):
        p.error('--guard-demand requires --demand-fallback and --sustain')
    if args.motion_support is not None and (args.ring or not args.clutter_check or not 0<args.motion_support<=1):
        p.error('--motion-support requires one detail camera, --clutter-check and a fraction in (0, 1]')
    if (args.decoder_threads is not None or args.prefetch) and not args.recording:
        p.error('--decoder-threads and --prefetch are only for --recording')
    if (args.anchor_mode or args.outline_sampling) and (args.sweep!='rank' or not args.normalize):
        p.error('anchor and outline sampling need --normalize --sweep rank')
    if args.outline_sampling and not args.pair:
        p.error('native outline sampling requires --pair MASK HEAD')
    if args.exposures is not None and (args.source is None or args.source.isdecimal()):
        p.error('--exposures requires --source with a video file')
    if args.clock=='poses' and not args.pid:
        p.error('pose clock requires --pid')
    if args.stride<1 or args.limit<0 or not 0<=args.delay<=5:
        p.error('invalid stride, frame limit or UDP buffer delay')
    with args.output.open('x',encoding='utf8') if args.output else nullcontext(sys.stdout) as out:
        run(args,out)


if __name__=='__main__':
    main()
