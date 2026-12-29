"""Transfer a frozen feature restart gate to a different source and native image size."""
import argparse
from datetime import datetime,timezone
import json
from math import dist,hypot,isfinite
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

import cv2
import psutil

from .field_scale import digest
from . import intake_spacing as match
from . import relock_trial as trial
from . import pregap
from .pass_checks import AIRPORTS

SEED=54
CENTERS=((499,367),(612,356))
HALF=17
REGIONS={'central':(120,180,1160,540),'entire':(0,0,1280,720)}
LIMIT=1.25
DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE observations(region TEXT,frame INTEGER,t_s REAL,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 score REAL,side INTEGER,reason TEXT,spacing_px REAL,PRIMARY KEY(region,frame)) WITHOUT ROWID;
CREATE TABLE decisions(region TEXT,frame INTEGER,scene TEXT,method TEXT,status TEXT,emitted INTEGER,
 PRIMARY KEY(region,frame,scene,method),FOREIGN KEY(region,frame) REFERENCES observations) WITHOUT ROWID;
"""


def locate(gray,patches,region):
    # Same half-resolution matcher, scaled templates, score and ambiguity gates.
    l,t,r,b=region
    small=cv2.resize(gray[t:b,l:r],None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA)
    options=[]
    for n in match.SIZES:
        a,b=(match.peaks(small,cv2.resize(p,(n,n),interpolation=cv2.INTER_LINEAR)) for p in patches)
        options.extend(match.candidates(a,b,n))
    if not options:
        return (None,)*6+('absent',None)
    s,x,y,u,v,n=max(options)
    spacing=2.*hypot(u-x,v-y)
    ambiguous=any(score>=s-.035 and max(abs(2*(x-i)+n-size),abs(2*(u-j)+n-size))>.18*spacing
                  for score,i,_,j,_,size in options)
    status='weak' if s<.60 else 'ambiguous' if ambiguous else 'observed'
    return (l+2*x+n,t+2*y+n,l+2*u+n,t+2*v+n,s,n,status,spacing if status=='observed' else None)


def frames(path,slots,stop):
    cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        for i in range(max(slots)+1):
            if i%10==0:
                stop()
            if not cap.grab():
                raise ValueError('short clip')
            if i in slots:
                ok,image=cap.retrieve()
                if not ok or image.shape!=(720,1280,3):
                    raise ValueError('unexpected image')
                yield i,image
    finally:
        cap.release()


def extract(db,path,stop):
    raw=subprocess.check_output(['ffprobe','-v','error','-threads','1','-select_streams','v:0',
        '-show_entries','frame=best_effort_timestamp_time','-of','json',str(path.resolve(strict=True))])
    pts=[float(r['best_effort_timestamp_time']) for r in json.loads(raw)['frames']]
    if not all(map(isfinite,pts)) or any(b<=a for a,b in zip(pts,pts[1:])):
        raise ValueError('invalid presentation timestamps')
    slots=range(SEED,len(pts),2)
    if len(slots)<350:
        raise ValueError('incomplete timeline')
    for i,image in frames(path,slots,stop):
        gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        if i==SEED:
            patches=[gray[y-HALF:y+HALF,x-HALF:x+HALF].copy() for x,y in CENTERS]
        for name,crop in REGIONS.items():
            if i==SEED:
                row=(*CENTERS[0],*CENTERS[1],None,2*HALF,'observed',dist(*CENTERS))
            else:
                row=locate(gray,patches,crop)
            db.execute('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',(name,i,pts[i],*row))
        if i%100==0:
            print('Decoded',i,'of',len(pts),flush=True)
    for name in REGIONS:
        raw=[r[1:] for r in db.execute('SELECT * FROM observations WHERE region=? ORDER BY frame',(name,))]
        if [r[0] for r in raw]!=list(slots):
            raise ValueError('incomplete extraction')
        for scene in ('natural','masked'):
            rows=raw
            if scene=='masked':
                rows=[(*r[:-2],'ambiguous',None) if 6.<=r[1]<7.5 else r for r in raw]
            result={(k,m):s for k,m,s in trial.releases(rows,'natural')}
            for limit in (None,LIMIT):
                for frame,_,_,_,_,_,state,emit in pregap.guarded(rows,'natural',limit):
                    if limit is None:
                        if result[frame,'restart']!=state:
                            raise ValueError('ungated replay changed')
                    else:
                        result[frame,'ratio125']=state
            for (frame,method),status in result.items():
                if scene=='masked' and 6.<=pts[frame]<7.5:
                    status='masked'
                db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                    (name,frame,scene,method,status,int(status in ('accepted','restarted'))))
    return len(slots)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clip',type=Path)
    p.add_argument('database',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if a.database.exists() or a.database.suffix!='.sqlite' or a.until and a.until.tzinfo is None:
        p.error('new SQLite archive and an offset-aware deadline required')
    def stop():
        if (any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir])
                or psutil.virtual_memory().available<384*2**20
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stop requested or low memory')
    stop()
    cv2.setNumThreads(1)
    source=digest(a.clip)
    if source!=AIRPORTS['bhx'][-1]:
        raise ValueError('wrong clip')
    info=dict(study='relock_transfer_v1',source=source,seed=SEED,centers=CENTERS,side=2*HALF,
        scale_limit=LIMIT,stride=2,regions=REGIONS,mask_s=[6.,7.5],opencv=cv2.__version__,
        units='pixels and presentation seconds',created=datetime.now(timezone.utc).isoformat(),
        code={f.name:digest(f) for f in (Path(__file__),Path(match.__file__),Path(trial.__file__),
              Path(pregap.__file__),Path(trial.frozen.__file__))})
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'replay.sqlite'
        db=sqlite3.connect(path)
        try:
            db.executescript('PRAGMA user_version=1; PRAGMA foreign_keys=ON;'+DDL)
            n=extract(db,a.clip,stop)
            info['slots']=n
            db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            db.commit()
            if (db.execute('PRAGMA quick_check').fetchone()!=('ok',) or
                    db.execute('PRAGMA foreign_key_check').fetchone() or digest(a.clip)!=source or
                    db.execute('SELECT count(*) FROM decisions').fetchone()[0]!=n*16):
                raise ValueError('incomplete study or source changed')
        finally:
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)


if __name__=='__main__':
    main()
