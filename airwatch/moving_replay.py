"""Offscreen moving-camera replay. Only the harness knows the test homography."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from optics import lens_from_record
from .live_group import GroupTracker
from .pixel_tracks import pixels,Recognition
from .reference_trials import projection
from .stabilized_eye import Stabilizer

MODES=('registered','trim','fixed')


def movement(lens,t):
    """Held-out camera motion with two rates on each axis. Starts at identity."""
    roll=.17*np.sin(1.19*t)-.07*np.sin(2.1*t)
    up=.038*np.sin(1.65*t)+.017*np.sin(3.2*t)
    pan=.133*np.sin(1.02*t)+.062*np.sin(2.28*t)
    zoom=1.+.073*np.sin(1.45*t)-.026*np.sin(2.62*t)
    turn=Rotation.from_rotvec(np.deg2rad([roll,up,pan])).as_matrix()
    f=zoom*lens.f
    x,y=lens.center
    pinhole=np.array([[x,f,0.],[y,0.,-f],[1.,0.,0.]])
    return pinhole@turn@lens.R@np.linalg.inv(projection(lens))


class Eye:
    def __init__(self,path,profile,mode):
        data=json.loads((path/'capture.json').read_text())
        self.meta=dict(edge=data['edge'],cameras=dict(cam0=data['cameras']['cam0']),
                       settled=True,time_s=0.)
        self.lens=lens_from_record(self.meta,0,True)
        self.reader=iter(pixels(path,data['frames']))
        self.tracker=Recognition(profile)
        self.tracker.prepare(self.meta)
        self.mode=mode
        self.motion=Stabilizer(self.lens) if mode!='fixed' else None
        self.nominal=projection(self.lens)

    def detect(self,s,image):
        begin=perf_counter()
        if self.mode=='registered':
            image=self.motion.step(s,image)
        elif self.mode=='trim':
            image=self.motion.rectify(image,self.nominal)
        prepared=perf_counter()
        if image is None:
            return [],False,prepared-begin,0.
        rows=self.tracker.step(dict(self.meta,time_s=s/30.),image)
        view=[]
        for r in rows:
            if self.motion is not None and not self.motion.visible(r):
                continue
            # A reset after a long registration outage starts a new ID namespace.
            key=(self.tracker.epochs-1)*1000000+int(r['track'])
            view.append(dict(track=key,model=r['model'],center_px=list(map(float,r['center_px'])),
                             anchor_px=list(map(float,r['anchor_px'])),
                             width_px=float(r['width_px']),height_px=float(r['height_px'])))
        return view,True,prepared-begin,perf_counter()-prepared


def frames(reader):
    return next(reader,(None,None))


def common(left,right):
    """Synchronize exposures exactly, without assuming gap-free input files."""
    a,x=frames(left)
    b,y=frames(right)
    while a is not None and b is not None:
        if a==b:
            yield a,x,y
            a,x=frames(left)
            b,y=frames(right)
        elif a<b:
            a,x=frames(left)
        else:
            b,y=frames(right)


def simulate(base,mode,profile,stopped):
    if not (base/'complete').is_file() or mode not in MODES:
        raise ValueError('incomplete source or unknown mode')
    a,b=Eye(base/'0',profile,'fixed'),Eye(base/'1',profile,mode)
    group=GroupTracker(a.lens,b.lens)
    samples=[]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for s,x,y in common(a.reader,b.reader):
            if len(samples)%30==0 and stopped():
                raise InterruptedError('stop requested')
            if mode=='registered':
                y=cv2.warpPerspective(y,movement(b.lens,s/30.),(b.lens.w,b.lens.h))
            start=perf_counter()
            job=pool.submit(a.detect,s,x)
            right,valid,reg,detect=b.detect(s,y)
            left,_,_,other=job.result()
            processing=perf_counter()
            outputs=group.step(s,left,right)
            done=perf_counter()
            for record in outputs:
                if record['prediction'] is not None:
                    record['prediction']=record['prediction'].tolist()
            samples.append(dict(slot=s,available=valid,views=[left,right],group=outputs,
                                seconds=[reg,other,detect,done-processing,done-start]))
    if not samples or samples[0]['slot']!=0:
        raise ValueError('missing reference')
    summary=dict(shot=base.name.split('_')[0],sky=base.name.split('_')[1],
                 mode=mode,profile=b.tracker.name,edge=a.lens.w,group=True,
                 epochs=[a.tracker.epochs,b.tracker.epochs])
    return dict(summary=summary,samples=samples,
                cameras=dict(cam0=a.meta['cameras']['cam0'],cam1=b.meta['cameras']['cam0']))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    p.add_argument('pairs',type=Path,nargs='+')
    p.add_argument('--profile',choices=['guarded','bundled'],default='guarded')
    p.add_argument('--mode',choices=MODES,default='registered')
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    args=p.parse_args()
    if args.until is not None and args.until.tzinfo is None:
        p.error('deadline must include UTC offset')
    cv2.setNumThreads(1)
    def stopped():
        return ((args.until is not None and datetime.now(timezone.utc)>=args.until)
                or any((d/'STOP').exists() for d in [args.output,*args.stop_dir]))
    for base in args.pairs:
        if stopped():
            raise SystemExit('stopped')
        directory=args.output/base.name
        if (directory/'complete').is_file():
            label=(directory/'complete').read_text()
            if label!=args.mode+'/'+args.profile:
                p.error('refusing to mix configurations')
            continue
        directory.mkdir(parents=True,exist_ok=False)
        result=simulate(base,args.mode,args.profile,stopped)
        with (directory/'motion.json').open('x') as target:
            json.dump(result,target,allow_nan=False,separators=(',',':'))
        (directory/'complete').write_text(args.mode+'/'+args.profile)
        rows=result['samples']
        print(base.name,len(rows),sum(r['available'] for r in rows),len(rows[-1]['group']),
              round(1000*np.mean([r['seconds'][-1] for r in rows]),2),flush=True)


if __name__=='__main__':
    main()
