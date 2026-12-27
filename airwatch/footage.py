"""Offline image-only tower replay on local, uncalibrated video."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np

from optics import axes
from .tower import Recognition
from .sky_proposal import Sky
from .pan_motion import PanMotion
from .primary_proposal import Primary
from .primary_support import Support


def timestamps(video):
    raw = subprocess.check_output([
        'ffprobe','-v','error','-select_streams','v:0','-show_entries',
        'frame=best_effort_timestamp_time','-of','json',str(video.resolve(strict=True))])
    pts = np.asarray([float(row['best_effort_timestamp_time'])
                      for row in json.loads(raw)['frames']])
    if not len(pts) or not np.isfinite(pts).all() or np.any(np.diff(pts)<=0):
        raise ValueError('need strictly increasing presentation times')
    return pts


def sensor(width,height,fov,t):
    if not 0<height<=width or not 1<=fov<=120:
        raise ValueError('expected landscape frame and 1 to 120 degree field')
    # Nominal intrinsics only. No geodetic interpretation of the resulting rays.
    forward,right,up = axes(0.)
    cam = dict(fov=fov,projection=1,fit=1,height=height,cx=(width-1)/2,cy=(width-1)/2,
               k=[0.]*4,f_px=float(width/2/np.tan(np.radians(fov/2))),enu=[0.,0.,0.],
               forward=forward.tolist(),right=right.tolist(),up=up.tolist())
    return dict(edge=width,time_s=float(t),settled=True,seek_stamp=0.,cameras={'cam0':cam})


def observation(row):
    x,y = map(float,row['center_px'])
    a,b = float(row['width_px'])/2,float(row['height_px'])/2
    if not np.isfinite([x,y,a,b]).all() or min(a,b)<=0:
        raise ValueError('invalid detection')
    return dict(box=[x-a,y-b,x+a,y+b],model=row['model'] or None,track=int(row['track']))


def replay(video,output,profile='auto',stride=3,fov=12.,factory=Recognition):
    if stride<1 or output.exists():
        raise ValueError('need positive stride and unused output path')
    digest = sha256()
    with video.open('rb') as src:
        for chunk in iter(lambda:src.read(1024**2),b''):
            digest.update(chunk)
    pts = timestamps(video)
    uncalibrated = profile in ('sky','clear','treeline','pan','primary','supported')
    support = Support('previous') if profile=='supported' else None
    if profile in ('primary','supported'):
        reader = Primary()
    elif profile=='pan':
        reader = PanMotion()
    else:
        reader = Sky(profile) if uncalibrated else factory(profile)
    capture = cv2.VideoCapture(str(video))
    counts = Counter()
    seen = sampled = 0
    dimensions = None
    start = time.perf_counter()
    tmp = output.with_suffix(output.suffix+'.part')
    try:
        with tmp.open('x',encoding='utf8') as stream:
            for i,stamp in enumerate(pts):
                if not capture.grab():
                    raise ValueError(f'premature end at frame {i}')
                if i%stride:
                    continue
                ok,image = capture.retrieve()
                if not ok:
                    raise ValueError(f'cannot decode frame {i}')
                h,w = image.shape[:2]
                if dimensions and dimensions!=(w,h):
                    raise ValueError('changing frame dimensions')
                dimensions = w,h
                meta = (dict(time_s=float(stamp-pts[0])) if uncalibrated
                        else sensor(w,h,fov,stamp-pts[0]))
                rows = [observation(row) for row in reader.step(meta,image)]
                if support and not support.accept(float(stamp),rows[0]['box'] if rows else None):
                    rows = []
                counts.update(row['model'] or 'unresolved' for row in rows)
                sampled += 1
                seen += bool(rows)
                record = dict(frame=i,pts_s=float(stamp),detections=rows)
                stream.write(json.dumps(record,allow_nan=False)+'\n')
            if capture.grab():
                raise ValueError('more decoded frames than timestamps')
        tmp.rename(output)
    finally:
        capture.release()
    elapsed = time.perf_counter()-start
    name = reader.name+' with prior frame support' if support else reader.name
    return dict(sha256=digest.hexdigest(),profile=name,frames=len(pts),
                first_pts_s=float(pts[0]),last_pts_s=float(pts[-1]),dimensions=dimensions,
                stride=stride,nominal_fov=None if uncalibrated else fov,sampled=sampled,epochs=reader.epochs,
                frames_with_rows=seen,rows=dict(counts),elapsed_s=elapsed,
                samples_per_second=sampled/elapsed)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--model',choices=['auto','bundled','guarded','sky','clear','treeline','pan',
                                      'primary','supported'],default='auto')
    p.add_argument('--stride',type=int,default=3)
    p.add_argument('--fov',type=float,default=12.)
    a = p.parse_args()
    cv2.setNumThreads(1)
    print(json.dumps(replay(a.video,a.output,a.model,a.stride,a.fov),indent=2))
