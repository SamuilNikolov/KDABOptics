"""Separate image-feature check on a second recording, using previously saved aircraft boxes."""
import argparse
import csv
from datetime import datetime,timezone
import json
from math import hypot
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import psutil

from . import field_scale
from .pass_checks import AIRPORTS

SLOTS=range(360,1080,3)
TEMPLATE=393
CROP=(500,400,1540,760)
CENTERS=((878,669),(985,670))
SIZES=tuple(range(14,47,3))
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE samples(frame INTEGER PRIMARY KEY,t_s REAL,box_status TEXT,width_px REAL,height_px REAL,
 x1 REAL,y1 REAL,x2 REAL,y2 REAL,score REAL,side INTEGER,feature_status TEXT,spacing_px REAL);
CREATE TABLE series(frame INTEGER REFERENCES samples,method TEXT,t_s REAL,raw_or_trend_px REAL,
 reference_px REAL,stage TEXT,factor REAL,predicted_px REAL,error_pct REAL,
 prior INTEGER,dt_s REAL,growth_per_s REAL,reference_per_s REAL,error_per_s REAL,
 PRIMARY KEY(frame,method)) WITHOUT ROWID;
"""


def timestamps(path):
    raw=subprocess.check_output(['ffprobe','-v','error','-threads','1','-select_streams','v:0',
        '-show_entries','frame=best_effort_timestamp_time','-of','json',str(path.resolve(strict=True))])
    pts=[float(r['best_effort_timestamp_time']) for r in json.loads(raw)['frames']]
    if len(pts)<SLOTS.stop or not np.isfinite(pts).all() or not (np.diff(pts)>0).all():
        raise ValueError('nonmonotone timing or short clip')
    return pts


def peaks(image,kernel):
    matches=cv2.matchTemplate(image,kernel,cv2.TM_CCOEFF_NORMED)
    match=cv2.dilate(matches,np.ones((13,13),np.uint8))
    ys,xs=np.where((matches==match)&(matches>=.48))
    return sorted(((float(matches[y,x]),int(x),int(y)) for y,x in zip(ys,xs)),reverse=True)[:8]


def candidates(a,b,side):
    for sa,x,y in a:
        for sb,u,v in b:
            dx=u-x
            if 2.3*side<=dx<=4.5*side and abs(y-v)<=.16*dx:
                score=(sa+sb)/2.
                yield score,x,y,u,v,side


def locate(gray,patches):
    """A fixed search region and intake templates. No detector input."""
    l,t,r,b=CROP
    region=cv2.resize(gray[t:b,l:r],None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA)
    options=[]
    for n in SIZES:
        a,b=(peaks(region,cv2.resize(p,(n,n),interpolation=cv2.INTER_LINEAR)) for p in patches)
        options.extend(candidates(a,b,n))
    if not options:
        return (None,)*6+('absent',None)
    s,x,y,u,v,n=max(options)
    spacing=2.*hypot(u-x,v-y)
    ambiguous=any(score>=s-.035 and max(abs(2*(x-i)+n-size),abs(2*(u-j)+n-size))>.18*spacing
                  for score,i,_,j,_,size in options)
    status='weak' if s<.60 else 'ambiguous' if ambiguous else 'observed'
    return (l+2*x+n,t+2*y+n,l+2*u+n,t+2*v+n,s,n,status,spacing if status=='observed' else None)


def boxes(path,pts):
    rows={}
    with path.open(newline='') as f:
        for r in csv.DictReader(f):
            if r['clip']!='b739':
                continue
            i=int(r['frame'])
            if i not in SLOTS:
                continue
            if i in rows or abs(float(pts[i])-float(r['pts_s']))>.0001:
                raise ValueError('duplicate or unmatched exposure')
            if r['box_source']=='none' and not r['xyxy_px']:
                rows[i]=('missing',None,None)
            elif r['box_source']=='airplane':
                x,y,u,v=json.loads(r['xyxy_px'])
                if not (0<=x<u<=1920 and 0<=y<v<=1080):
                    raise ValueError('invalid box')
                rows[i]=('detected',u-x,v-y)
            else:
                raise ValueError('unexpected box source')
    if set(rows)!=set(SLOTS):
        raise ValueError('incomplete detector record')
    return rows


def measure(video,stop):
    cap=cv2.VideoCapture(str(video),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    pending={}
    try:
        for i in range(SLOTS.stop):
            if i%30==0:
                stop()
            if not cap.grab():
                raise ValueError('truncated video')
            if i not in SLOTS:
                continue
            ok,bgr=cap.retrieve()
            if not ok or bgr.shape!=(1080,1920,3):
                raise ValueError('wrong frame size')
            gray=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
            if i<TEMPLATE:
                pending[i]=gray
                continue
            if i==TEMPLATE:
                patches=[gray[y-16:y+16,x-16:x+16].copy() for x,y in CENTERS]
                for key,image in pending.items():
                    yield key,locate(image,patches)
                pending.clear()
            yield i,locate(gray,patches)
    finally:
        cap.release()

def score(rows):
    if [r[0] for r in rows]!=list(SLOTS):
        raise ValueError('missing exposure slots')
    valid=[(i,t,w,h,feature[-1]) for i,t,status,w,h,*feature in rows if status=='detected']
    if not valid or valid[0][1]+2.<dict((r[0],r[1]) for r in rows)[TEMPLATE]:
        raise ValueError('template outside calibration')
    for method in field_scale.METHODS:
        results=list(field_scale.measure(valid,method))
        summary=field_scale.summarize(results)
        summary.update(scheduled=len(rows),no_box=len(rows)-len(valid),
                       feature_count=sum(r[-1] is not None for r in rows))
        yield results,summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('video','detections','database','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        p.error('choose fresh paths and include an offset for any deadline')
    def stop():
        if (psutil.virtual_memory().available<400*1024**2
                or any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    cv2.setNumThreads(1)
    source=field_scale.digest(a.video)
    if source!=AIRPORTS['b739'][-1]:
        raise ValueError('different footage')
    prior=field_scale.digest(a.detections)
    pts=timestamps(a.video)
    labels=boxes(a.detections,pts)
    rows=[(i,float(pts[i]),*labels[i],*values) for i,values in measure(a.video,stop)]
    info=dict(study='intake_spacing_v1',source=source,boxes=prior,
              opencv=cv2.__version__,numpy=np.__version__,created_utc=datetime.now(timezone.utc).isoformat(),
              units='pixels and clip-relative PTS seconds',slot_bounds=[SLOTS.start,SLOTS.stop,SLOTS.step],
              crop=CROP,template=TEMPLATE,template_centers=CENTERS,sides=SIZES,
              code={q.name:field_scale.digest(q) for q in [Path(__file__),Path(field_scale.__file__)]})
    summaries=[]
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'intakes.sqlite'
        db=sqlite3.connect(path)
        try:
            db.executescript('PRAGMA user_version=1; PRAGMA foreign_keys=ON;'+DDL)
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            db.executemany('INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
            for results,summary in score(rows):
                db.executemany('INSERT INTO series VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',results)
                summaries.append(summary)
            db.commit()
            if (db.execute('PRAGMA integrity_check').fetchone()!=('ok',)
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or field_scale.digest(a.video)!=source or field_scale.digest(a.detections)!=prior):
                raise ValueError('source or database changed')
        finally:
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(summaries)
    print('Verified',len(rows),'frames and',len(summaries),'measures')


if __name__=='__main__':
    main()
