"""Check a one-second feature timeout and a candidate restart on a separate recording."""
import argparse
import csv
from datetime import datetime,timezone
import json
from math import dist,isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import cv2
import psutil

from . import intake_spacing as extractor
from . import intake_timeout as frozen
from .field_scale import digest

# Same verified source as the earlier Delta control in pass_trial.
SOURCE='0873a909bcffe5be8ac8967157b1746527a24e7095efece942593f3d5163b6d8'
SLOTS=range(300,1080,3)
CHECKS=range(300,1080,30)
CENTERS=((992,480),(1137,479))
HALF_SIDE=21
SCENES=('natural','masked')
METHODS=('direct','timeout','restart')
DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE observations(frame INTEGER PRIMARY KEY,t_s REAL,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 score REAL,side INTEGER,reason TEXT,spacing_px REAL);
CREATE TABLE hand(frame INTEGER PRIMARY KEY REFERENCES observations,x1 REAL,y1 REAL,x2 REAL,y2 REAL,
 visibility TEXT);
CREATE TABLE decisions(frame INTEGER REFERENCES observations,scene TEXT,method TEXT,status TEXT,
 emitted INTEGER,normalized_error REAL,PRIMARY KEY(frame,scene,method)) WITHOUT ROWID;
"""


def references(path):
    result={}
    with path.open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=int(row['frame'])
            coords=tuple(float(row[x]) for x in ('x1','y1','x2','y2'))
            visible=row['visibility']
            if (key in result or visible not in ('clear','partial','unscorable')
                    or not all(isfinite(x) for x in coords)
                    or visible!='unscorable' and not (0<=coords[0]<coords[2]<1920 and
                          0<=coords[1]<1080 and 0<=coords[3]<1080)):
                raise ValueError('invalid reference')
            result[key]=(*coords,visible)
    if set(result)!=set(CHECKS):
        raise ValueError('expected one reference every 30 frames')
    return result


def score(reference,feature):
    """Larger center error in units of the manually estimated separation."""
    if reference is None or reference[4]=='unscorable':
        return None
    spacing=dist(reference[:2],reference[2:4])
    return max(dist(reference[:2],feature[:2]),dist(reference[2:4],feature[2:4]))/spacing


def compatible(a,b):
    if a is None or b is None:
        return False
    t,x,y,u,v,d=a
    s,i,j,k,l,m=b
    return (0.<s-t<=.16 and abs(m/d-1.)<=.10 and
            max(dist((x,y),(i,j)),dist((u,v),(k,l)))<=.25*d)


def releases(rows,scene):
    # The state machine cannot see the manual checks.
    original=[]
    for i,t,*data in rows:
        value,reason=data[-1],data[-2]
        if scene=='masked' and 15.<=t<16.5:
            value,reason=None,'masked'
        original.append((i,t,value,reason))
    last=previous=None
    streak=0
    for r,o,timeout in zip(rows,original,frozen.screen(original),strict=True):
        i,t,value,reason=o
        yield i,'direct',('accepted' if value is not None else reason)
        yield i,'timeout',timeout[2]
        if value is None:
            previous=None
            streak=0
            yield i,'restart',reason
            continue
        current=(t,*r[2:6],value)
        if last is None or t-last<=1.:
            status='accepted'
        else:
            streak=streak+1 if compatible(previous,current) else 1
            status='restarted' if streak>=3 else 'pending'
        if status!='pending':
            last=t
            streak=0
        previous=current
        yield i,'restart',status


def extract(file,stop):
    pts=extractor.timestamps(file)
    cap=cv2.VideoCapture(str(file),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        for i in range(SLOTS.stop):
            if i%30==0:
                stop()
            if not cap.grab():
                raise ValueError('short clip')
            if i not in SLOTS:
                continue
            ok,image=cap.retrieve()
            if not ok or image.shape!=(1080,1920,3):
                raise ValueError('unsupported frame')
            gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            if i==SLOTS.start:
                a=HALF_SIDE
                patches=[gray[y-a:y+a,x-a:x+a].copy() for x,y in CENTERS]
            yield i,pts[i],*extractor.locate(gray,patches)
    finally:
        cap.release()


def collect(db,rows,hand):
    if [r[0] for r in rows]!=list(SLOTS):
        raise ValueError('missing images')
    db.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
    db.executemany('INSERT INTO hand VALUES (?,?,?,?,?,?)',((idx,*r) for idx,r in hand.items()))
    features={r[0]:r[2:6] for r in rows}
    for scene in SCENES:
        for idx,method,status in releases(rows,scene):
            emitted=status in ('accepted','restarted')
            err=score(hand.get(idx),features[idx]) if emitted and idx!=SLOTS.start else None
            db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?)',
                       (idx,scene,method,status,int(emitted),err))


def report(db):
    db.row_factory=sqlite3.Row
    for scene in SCENES:
        for method in METHODS:
            data=list(db.execute("""SELECT * FROM decisions JOIN observations USING(frame)
                LEFT JOIN hand USING(frame) WHERE scene=? AND method=? AND frame>? ORDER BY frame""",
                (scene,method,SLOTS.start)))
            if len(data)!=259:
                raise ValueError('missing outcomes')
            for tag in ('all','clear','partial'):
                checks=[x for x in data if x['visibility'] in ('clear','partial')
                        and (tag=='all' or x['visibility']==tag)]
                values=[r['normalized_error'] for r in checks if r['normalized_error'] is not None]
                yield dict(scene=scene,method=method,visibility=tag,
                    scheduled=len(data),emitted=sum(x['emitted'] for x in data),
                    masked=sum(x['status']=='masked' for x in data),
                    gap_withheld=sum(x['status'] in ('lost_lock','pending') for x in data),
                    restarts=sum(x['status']=='restarted' for x in data),
                    checks=len(checks),measured=len(values),withheld=len(checks)-len(values),
                    within06=sum(x<=.06 for x in values),within12=sum(x<=.12 for x in values),
                    within18=sum(x<=.18 for x in values),wrong12=sum(x>.12 for x in values))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('clip','checks','database','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        p.error('use fresh files and a deadline with offset')
    def stop():
        if (any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir])
                or psutil.virtual_memory().available<384*2**20
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped or low memory')
    stop()
    cv2.setNumThreads(1)
    if digest(a.clip)!=SOURCE:
        raise ValueError('source mismatch')
    hashes={k.name:digest(k) for k in (Path(__file__),Path(extractor.__file__),Path(frozen.__file__))}
    info=dict(study='relock_v1',source=SOURCE,checks=digest(a.checks),code=hashes,
        opencv=cv2.__version__,created_utc=datetime.now(timezone.utc).isoformat(),
        slot_bounds=[SLOTS.start,SLOTS.stop,SLOTS.step],centers=CENTERS,
        template_side=2*HALF_SIDE,seconds='clip presentation time',unit='image pixels')
    hand=references(a.checks)
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'review.sqlite'
        db=sqlite3.connect(path)
        try:
            db.executescript('PRAGMA user_version=1;PRAGMA foreign_keys=ON;'+DDL)
            db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            collect(db,list(extract(a.clip,stop)),hand)
            db.commit()
            data=list(report(db))
            if (db.execute('PRAGMA quick_check').fetchone()[0]!='ok'
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or digest(a.clip)!=SOURCE or digest(a.checks)!=info['checks']):
                raise ValueError('changed source or failed integrity')
        finally:
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
    print('Scored',len(data),'feature comparisons')


if __name__=='__main__':
    main()
