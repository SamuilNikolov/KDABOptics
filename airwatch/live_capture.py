"""Offscreen live two-camera timing with one simultaneous optical atlas."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
from time import perf_counter
from types import SimpleNamespace

import cv2
import numpy as np

from optics import lens_from_record
from sitegeo import ROOT, llh
from .live_pair import BufferTracker, HZ, SLOTS, assess
from .live_group import GroupTracker
from .stage_timer import StageTimer
from .pixel_capture import SHOTS, SKIES, STORE, Trial, stations, stopping
from .pixel_tracks import Recognition, FIELDS
from .wing_trials import vote


def layout(shot):
    """Use the diagonals of a simulated 20 m square, centered at the roof."""
    heading,pitch,fov=SHOTS[shot][1][0]
    theta=np.deg2rad(heading)
    axis=np.array([np.cos(theta),-np.sin(theta),0.])
    center=stations(shot)[0]
    return [(center+side*10.*np.sqrt(2.)*axis,heading-side*.65,pitch,fov)
            for side in (-1,1)]


def ready(m,poses):
    if 'aircraft' in m or 'poses' in m or m.get('rejected',0):
        raise ValueError('truth or rejected control in live stream')
    if (m.get('active_sensors')!=2 or m.get('step_hz')!=HZ or not m['settled']
            or not m.get('site_settled',True)):
        return False
    for i,(eye,heading,pitch,fov) in enumerate(poses):
        c=m['cameras']['cam'+str(i)]
        h,p=np.deg2rad([heading,pitch])
        axis=[np.sin(h)*np.cos(p),np.cos(h)*np.cos(p),np.sin(p)]
        if (c.get('projection')!=1 or abs(c['fov']-fov)>1.e-5
                or np.linalg.norm(np.subtract(c['forward'],axis))>.0004
                or np.linalg.norm(np.subtract(c['enu'],eye))>.025
                or c['height']!=m['edge']*9//16):
            return False
    return True


def split(frame,lut):
    import tower_weather as weather
    m=frame.meta
    edge=m['edge']
    if frame.bgr.shape!=(edge,2*edge,3):
        raise ValueError('need one synchronized upper pair')
    h=edge*9//16
    y=(edge-h)//2
    return [weather.apply_response(frame.bgr[y:y+h,i*edge:(i+1)*edge],lut)
            for i in range(2)]


def rows(tracker,camera,edge,slot,image):
    # Each tracker receives only its own calibration and exposure.
    meta=dict(edge=edge,settled=True,time_s=slot/HZ,cameras={'cam0':camera})
    items=tracker.step(meta,image)
    if tracker.epochs!=1:
        raise ValueError('camera reset, cannot reuse track identities')
    return [{k:r[k] for k in FIELDS} for r in items]


def json_value(x):
    if isinstance(x,(np.ndarray,np.generic)):
        return x.tolist()
    raise TypeError('unsupported record type')


class Live(Trial):
    def flags(self,args):
        opts=super().flags(args)[2:]
        return ['-OpticsActive=2','-OpticsPlates=2','-OpticsCropTransfer',*opts]

    def configure(self,sub,ev_shift=0.):
        import tower_weather as weather
        import studio_profile
        profile=weather.recipe(self.weather)
        packets=weather.packets(profile)
        requested_ev=packets[3][2]['ev']+ev_shift
        if not 0.<=requested_ev<=24.:
            raise ValueError('invalid exposure offset')
        stamps=[self.send(k,n,**data) for k,n,data in packets[:3]]
        start=SHOTS[self.shot][0]
        poses=layout(self.shot)
        lon,lat,h=llh(stations(self.shot)[0])
        rig_heading=SHOTS[self.shot][1][0][0]+45.
        pause=self.send('replay','fleet',seconds=start,rate=0.)
        self.send('rig','rig',lon=float(lon),lat=float(lat),h=float(h),
                  heading=rig_heading,pitch=0.,roll=0.)
        for i,(_,yaw,pitch,fov) in enumerate(poses):
            name='cam'+str(i)
            arm=10.*(2*i-1)
            self.send('camera',name,forward=arm,right=arm,up=0.,
                      heading=yaw-rig_heading,pitch=pitch,roll=0.)
            self.send('lens',name,ev=requested_ev,fov=fov)
            self.send('format',name,projection=1,fit=1,aspect=16./9.,fov=fov)
            self.send('response',name,**studio_profile.camera_response(True))
        until=perf_counter()+35.
        count=0
        while count<12:
            if stopping(self.path.parent.parent):
                raise InterruptedError('stop requested')
            m=sub.read(12,top_pair_only=True).meta
            if perf_counter()>until:
                for key in ('cam0','cam1'):
                    c=m['cameras'][key]
                    print(key,c['enu'],c['forward'],c['height'],c['fov'])
                raise TimeoutError('cameras did not settle')
            good=(ready(m,poses) and m['seek_stamp']==pause
                  and all(abs(m['cameras'][name]['ev']-requested_ev)<1.e-5
                          for name in ('cam0','cam1'))
                  and weather.acknowledged(profile,m,stamps))
            count=count+1 if good else 0
        return m,poses,profile,stamps

    def capture(self,sub,args):
        import tower_weather as weather
        trackers=[Recognition(args.profile) for _ in range(2)]
        if args.primary_only:
            for tracker in trackers:
                if not tracker.guarded:
                    raise ValueError('primary-only comparison requires guarded weights')
                tracker.settings.update(demand_fallback=False,guard_demand=False)
                tracker.name='Primary 811'
        m,poses,profile,stamps=self.configure(sub,args.ev_shift)
        print('Two cameras ready',self.shot,self.weather,trackers[0].name,flush=True)
        lut=weather.response(profile)
        lenses=[lens_from_record(m,i,True) for i in range(2)]
        track=BufferTracker(*lenses)
        group=GroupTracker(*lenses) if args.group else None
        start=SHOTS[self.shot][0]
        samples=[]
        timing=[]
        snaps=[]
        setup_ms=0.
        if not args.cold:
            tic=perf_counter()
            for i,tracker in enumerate(trackers):
                tracker.prepare(dict(edge=m['edge'],settled=True,time_s=0.,
                                     cameras={'cam0':m['cameras']['cam'+str(i)]}))
            setup_ms=round(1000.*(perf_counter()-tic),2)
        timers=[StageTimer(t) for t in trackers] if args.stages else []
        stats=sub.stats()
        with ThreadPoolExecutor(max_workers=2) as pool:
            until=perf_counter()+85.
            seek=self.send('replay','fleet',seconds=start,rate=1.)
            while True:
                if stopping(self.path.parent.parent) or perf_counter()>until:
                    raise InterruptedError('capture deadline or stop')
                frame=sub.read(10,top_pair_only=True)
                meta=frame.meta
                if meta['seek_stamp']!=seek:
                    continue
                if (not ready(meta,poses) or not weather.acknowledged(profile,meta,stamps)
                        or not all(abs(meta['cameras'][k]['ev']-m['cameras'][k]['ev'])<1.e-5
                                   for k in ('cam0','cam1'))):
                    raise ValueError('live control changed')
                f=(meta['time_s']-start)*HZ
                slot=round(f)
                if slot>=SLOTS:
                    break
                if abs(f-slot)>.001:
                    raise ValueError('off the simulation grid')
                images=split(frame,lut)
                tasks=[pool.submit(rows,trackers[i],meta['cameras']['cam'+str(i)],
                                   meta['edge'],slot,image) for i,image in enumerate(images)]
                views=[task.result() for task in tasks]
                costs=[timer.finish(trackers[i]) for i,timer in enumerate(timers)]
                prediction=track.step(slot,*views)
                label=None
                if track.matches and track.matches[-1][0]==slot:
                    label=vote(*[r['model'] for r in track.matches[-1][1:]])
                extra=group.step(slot,*views) if group else None
                finished=perf_counter()
                timing.append((slot,frame.serial,frame.captured,frame.published,
                               frame.received,finished))
                samples.append(dict(slot=slot,views=views,prediction=prediction,label=label,
                                    group=extra,stages=costs))
                if len(snaps)<3 and slot>=90+len(snaps)*135:
                    snaps.append((slot,images))
                if slot==SLOTS-1:
                    break
        end_stats=sub.stats()
        summary=assess(timing)
        summary.update(shot=self.shot,sky=self.weather,profile=trackers[0].name,
                       setup_ms=setup_ms,group=args.group,ev_shift=args.ev_shift,
                       edge=m['edge'],cube=m['cube'],lock_slot=track.lock_slot,
                       matched=sum(s>=(track.lock_slot or SLOTS) for s,_,_ in track.matches),
                       solved=sum(r['prediction'] is not None for r in samples),
                       labels=sum(r['label'] is not None for r in samples),
                       gpu_skips=end_stats['gpu_skips']-stats['gpu_skips'])
        data=dict(summary=summary,timing=timing,samples=samples,key=track.key,
                  cameras={k:m['cameras'][k] for k in ('cam0','cam1')})
        with (self.path/'live.json').open('x') as out:
            json.dump(data,out,default=json_value,allow_nan=False)
        for s,images in snaps:
            if not cv2.imwrite(str(self.path/f'pair-{s}.jpg'),np.hstack(images),[1,96]):
                raise IOError('snapshot write failed')
        print(json.dumps(summary),flush=True)


def main():
    import bridge
    import weather_studio as studio
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('shot',choices=SHOTS)
    p.add_argument('sky',choices=SKIES)
    p.add_argument('take',type=int,choices=range(1,100))
    p.add_argument('--root',type=Path,default=STORE)
    p.add_argument('--profile',choices=('auto','guarded','bundled'),default='auto')
    p.add_argument('--cube',type=int,choices=(768,1024),default=1024)
    p.add_argument('--edge',type=int,choices=(960,1280,1536),default=1280)
    p.add_argument('--cold',action='store_true',help='defer analyzer initialization to frame zero')
    p.add_argument('--group',action='store_true',help='also evaluate exclusive multi-target tracks')
    p.add_argument('--ev-shift',type=float,default=0.,help='add stops to camera EV, negative brightens')
    p.add_argument('--stages',action='store_true',help='collect per-eye analyzer stage timings')
    p.add_argument('--primary-only',action='store_true',help='disable the second motion classifier and its guard')
    args=p.parse_args()
    if args.cold and args.stages:
        p.error('stage timings require prepared trackers')
    if stopping(args.root) or shutil.disk_usage(ROOT).free<15*1024**3:
        raise InterruptedError('stop requested or insufficient free space')
    cv2.setNumThreads(1)
    path=args.root/'live'/f'{args.shot}_{args.sky}_{args.take}'
    path.mkdir(parents=True,exist_ok=False)
    studio.output=path
    bridge.limits['fov']=(4,240)
    trial=Live(path,args.shot,args.sky)
    opts=SimpleNamespace(mode='view',edge=args.edge,cube=args.cube,grid=2,hz=HZ,cap=HZ,field=8.,
                         low_lag=True,detail=True,subject=None,active=2,light_check=False,
                         hybrid=False,seconds=165,start=SHOTS[args.shot][0],profile=args.profile,
                         cold=args.cold,group=args.group,stages=args.stages,ev_shift=args.ev_shift,
                         primary_only=args.primary_only)
    studio.run(opts,trial)
    (path/'complete').touch(exist_ok=False)


if __name__=='__main__':
    main()
