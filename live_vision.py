"""Optional co-resident video analysis for the local optics adapter.
Consumes only received RGB frames, per-frame calibration, timestamps and separate
measurement-channel messages. The stream contains no aircraft states by default.
"""
import math,threading,time
from collections import deque
from monitor import Monitor,PersistentGate
from optics import lens_from_record
from proposals import Classifier
from cadence import CadenceTracker
from stream import Subscriber
from frame_api import select_meta
from camera_isolation import Isolation,affected

class Session:
    """A scene cut or optical change invalidates temporal evidence and locks."""
    def __init__(self,ids,model,clock='scene',history_stride=1,paired_motion=False,isolate_cameras=False,compact=False,adaptive_noise=False):
        if clock not in ('scene','capture','poses'):raise ValueError('invalid clock')
        self.clock=clock
        self.ids=tuple(sorted(ids))
        self.model=model
        self.stride=history_stride
        if paired_motion and self.stride!=1:raise ValueError('paired motion needs unit stride')
        self.paired_motion=paired_motion
        if adaptive_noise and not paired_motion:raise ValueError('adaptive noise filtering needs paired motion')
        self.adaptive_noise=adaptive_noise
        self.compact=compact
        self.isolate_cameras=isolate_cameras
        self.last=None
        self.config=None
        self.epoch=0
        self.reset('startup')
    def reset(self,reason):
        self.last=None
        self.last_capture=None
        self.epoch+=1
        self.reason=reason
        self.tracker=None if self.paired_motion else CadenceTracker(self.model,self.stride)
        self.monitor=Monitor(self.ids)
        self.gates={k:PersistentGate() for k in self.ids}
        self.gaps={k:0 for k in self.ids}
        self.gap_times={}
        self.active=set()
        self.isolation=Isolation() if self.isolate_cameras else None
    def step(self,frame,report_lookup):
        meta=frame.meta
        if 'aircraft' in meta or 'poses' in meta:raise ValueError('disable OpticsStreamTruth for independent analysis')
        t={'scene':meta['time_s'],'capture':frame.captured,'poses':meta.get('pose_time_s')}[self.clock]
        if t is not None and (type(t) not in (int,float) or not math.isfinite(t) or t<0):
            raise ValueError('invalid frame timestamp')
        # A new random draw belongs to the same sensor. Changed noise power,
        # lens calibration, pose or sampling geometry starts a new interval.
        calibration={name:{k:v for k,v in lens.items() if k!='noise_key'}
                     for name,lens in meta['cameras'].items()}
        cfg=(meta['edge'],meta['seek_stamp'],calibration,meta['weather'],meta['settled'],
             meta.get('grid',1),meta.get('cube'),meta.get('shutter_ms',0),meta.get('shutter_samples',1))
        discontinuity=self.last is not None and (t is None or t<self.last or t-self.last>.35 or
                (self.clock=='poses' and t!=self.last and frame.captured-self.last_capture>.35))
        changed=None
        if self.config!=cfg:
            if self.config is not None:
                if self.isolation and not discontinuity and self.tracker is not None:
                    changed=affected(self.config,cfg)
                if not changed:self.reset('calibration, weather or replay changed')
            self.lenses=[lens_from_record(meta,i) for i in range(6)]
            if changed:self.isolation.invalidate(changed,self)
            self.config=cfg
        elif discontinuity:
            self.reset('timestamp discontinuity')
        if self.tracker is None:
            if self.adaptive_noise:
                from adaptive_motion import AdaptiveGuard
                self.tracker=AdaptiveGuard(self.model,self.lenses,self.compact)
            else:
                from guarded_motion import GuardedMotion
                self.tracker=GuardedMotion(self.model,self.lenses,self.compact)
        result=dict(frame=meta['frame'],serial=frame.serial,t=t,clock=self.clock,epoch=self.epoch,
            detector='adaptive_motion' if self.adaptive_noise else 'paired_motion' if self.paired_motion else 'network',
            compact_mount=self.compact,history_stride=self.stride,warmup_frames=self.tracker.warmup,
            grid=meta.get('grid',1),cube=meta.get('cube'),
            captured=frame.captured,time_s=meta['time_s'],edge=meta['edge'],seek_stamp=meta['seek_stamp'],
            layered=meta['layered'],last_reset=self.reason,skipped=frame.skipped,
            phase='settling',objects=[],tracks={},alerts=[],events=[],missing=[],unassigned=[])
        if self.isolation:
            self.isolation.install(self.tracker,self.paired_motion)
            result.update(warming_cameras=self.isolation.advance(self.tracker.i),changed_cameras=sorted(changed or []),
                          retired_cameras=sorted(self.isolation.retired))
        if not meta['settled']:return result
        if self.clock=='poses' and (t is None or self.last==t):
            result['phase']='awaiting_poses' if t is None else 'paused'
            return result
        if self.clock=='scene' and (not meta['running'] or meta['rate']==0 or self.last==t):
            result['phase']='paused'
            return result
        self.last=t
        self.last_capture=frame.captured
        # Detection and image-space tracking must finish before accessing reports.
        hits=self.tracker.step(frame.bgr)
        detector=self.tracker.propose.detector
        result['filtered_lenses']=list(detector.filtered)
        result['withheld_lenses']=list(detector.overload)
        result['objects']=hits
        result['unassigned']=[q['track'] for q in hits if q['hits']>=3]
        if self.tracker.i<=self.tracker.warmup:
            result['phase']='warming'
            return result
        reports=report_lookup(t,meta['seek_stamp'])
        result['reports']=sorted(reports)
        if not reports and not self.monitor.seen:
            result['phase']='visual_only'
            return result
        tracks=self.monitor.step(t,self.lenses,hits,reports)
        if tracks is None:
            result['phase']='acquiring'
            return result
        result.update(phase='monitoring',tracks=tracks)
        # A lack of evidence is distinct from an angular disagreement. The
        # sigmoid of the synthetic filter is never a probability of integrity.
        found={(q['camera'],q['track']):q for q in hits}
        assigned=set()
        for name,row in tracks.items():
            scores=[]
            for item in row['per_lens']:
                key=item['camera'],item['track']
                obs=found[key]
                assigned.add(item['track'])
                scores.append(obs['score'])
            row['evidence']=dict(min_proposal_score=min(scores,default=None),
                min_acquisition_votes=min((v['votes'] for v in row['per_lens']),default=None),
                acquisition_frames=self.monitor.acquisition)
            if self.paired_motion:
                row['evidence']['motion_only_views']=sum(found[q['camera'],q['track']]['route']=='paired_motion'
                                                         for q in row['per_lens'])
            if row['state']=='no_report' and row['views']>=self.monitor.minimum_views:
                if t-self.gap_times.get(name,t)>.16:self.gaps[name]=0
                self.gaps[name]+=1
                self.gap_times[name]=t
                if self.gaps[name]>=3:result['missing'].append(name)
                if self.gaps[name]==3:
                    result['events'].append(dict(id=name,t=t,frame=meta['frame'],serial=frame.serial,
                        epoch=self.epoch,seek_stamp=meta['seek_stamp'],kind='visual_without_report',
                        views=row['views'],evidence=row['evidence']))
            else:self.gaps[name]=0
            if self.gates[name].update(row):
                result['alerts'].append(name)
                if name not in self.active:
                    result['events'].append(dict(id=name,t=t,frame=meta['frame'],serial=frame.serial,
                        epoch=self.epoch,seek_stamp=meta['seek_stamp'],angle_deg=row['angle_deg'],
                        pixel_error=row['pixel_error'],views=row['views'],evidence=row['evidence'],kind='angular_disagreement'))
        result['unassigned']=[k for k in result['unassigned'] if k not in assigned]
        self.active=set(result['alerts'])
        return result

class Vision:
    def __init__(self,hub,ids,clock='scene',model=None,history_stride=1,paired_motion=False,isolate_cameras=False,compact=False,adaptive_noise=False):
        self.hub=hub
        self.state=Session(ids,Classifier() if model is None else model,clock,history_stride,paired_motion,isolate_cameras,compact,adaptive_noise)
        self.lock=threading.Lock()
        self.ready=threading.Condition(self.lock)
        self.capture=None
        self.stop=threading.Event()
        self.events=deque(maxlen=128)
        self.latest=None
        self.image=None
        self.status='waiting'
        self.failure=None
        self.worker=None
        self.requested_epoch=None
    def reacquire(self,epoch):
        """Deliberate trust boundary. Leave the simulator and report queues alone."""
        with self.lock:
            if type(epoch)!=int or self.status!='running' or self.latest is None or self.latest['epoch']!=epoch:
                raise ValueError('expected current running vision epoch')
            if time.perf_counter()-self.latest['captured']>1 or self.requested_epoch is not None:
                raise ValueError('vision stale or reset pending')
            self.requested_epoch=epoch
            return {'requested_epoch':epoch}
    def publish(self,frame,stats):
        begin=time.perf_counter()
        with self.lock:
            request,self.requested_epoch=self.requested_epoch,None
        if request==self.state.epoch:
            self.state.reset('operator requested fresh association')
        result=self.state.step(frame,self.hub.align_reports)
        now=time.perf_counter()
        result.update(producer=stats,analysis_ms=1000*(now-begin),latency_ms=1000*(now-frame.captured))
        if hasattr(frame,'published') and hasattr(frame,'received'):
            result.update(publish_ms=1000*(frame.published-frame.captured),
                receive_ms=1000*(frame.received-frame.published),dispatch_ms=1000*(begin-frame.received))
        for event in result['events']:event['latency_ms']=result['latency_ms']
        with self.lock:
            self.events.extend(result['events'])
            self.latest=result
            self.image=frame.bgr
            self.capture=select_meta(frame.meta)
            self.status='running'
            self.ready.notify_all()
        return result
    def snapshot(self):
        with self.lock:
            packet=dict(status=self.status,latest=self.latest,error=self.failure)
            if self.latest is not None:
                packet['age_ms']=1000*(time.perf_counter()-self.latest['captured'])
                if self.status=='running' and packet['age_ms']>1000:packet['status']='stale'
            return packet
    def run(self,sub,owns):
        try:
            while not self.stop.is_set():
                try:frame=sub.read(.25)
                except TimeoutError:continue
                self.publish(frame,sub.stats())
        except EOFError:pass
        except Exception as e:
            with self.lock:self.failure=f'{type(e).__name__}: {e}'
        finally:
            if owns:sub.close()
            with self.ready:
                self.status='error' if self.failure else 'ended'
                self.ready.notify_all()
    def start(self,pid=None,sub=None):
        if self.worker:raise RuntimeError('already started')
        owns=sub is None
        if owns:sub=Subscriber(pid)
        self.worker=threading.Thread(target=self.run,args=(sub,owns),name='KDAB vision',daemon=True)
        self.worker.start()
    def close(self):
        self.stop.set()
        if self.worker:
            self.worker.join(5)
            if self.worker.is_alive():raise TimeoutError('analysis did not stop')
