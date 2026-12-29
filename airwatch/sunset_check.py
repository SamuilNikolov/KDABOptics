"""Transfer frozen engine-pair checks to a backlit approach at native resolution."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from math import dist
from pathlib import Path
import sqlite3

import cv2
import numpy as np

from .continuous_pair import screen,MODES,read_verdicts
from .frozen_pairs import create
from .intake_spacing import timestamps
from .pass_checks import AIRPORTS
from .relock_inspect import catalog
from .relock_transfer import locate
from .reserve_protocol import digest

SEED=528
CENTERS=((230,198),(321,201))
STRIDE=3
CROP=(0,0,480,352)
POLICIES=('restart_only','scale','score80')


def decode(path,wanted,stop):
    cap=cv2.VideoCapture(str(path),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        i=0
        while cap.grab():
            if i%50==0:
                stop()
            if i in wanted:
                ok,img=cap.retrieve()
                if not ok or img.shape!=(352,480,3):
                    raise ValueError('decode failed')
                yield i,img
            i+=1
        if i!=len(wanted):
            raise ValueError('presentation and decoded frame counts differ')
    finally:
        cap.release()


def gather(a,db,stop):
    if digest(a.clip)!=AIRPORTS['bbu'][-1]:
        raise ValueError('unexpected clip')
    if [MODES[k] for k in POLICIES]!=[(0.,None,None),(0.,1.25,None),(.80,None,None)]:
        raise ValueError('changed feature checks')
    pts=timestamps(a.clip)
    info=dict(frames=len(pts),seed=SEED,centers=CENTERS,side_px=28,stride=STRIDE,crop=CROP,
              opencv=cv2.__version__,policies={k:MODES[k] for k in POLICIES})
    db.execute('INSERT INTO meta VALUES (?,?)',('settings',json.dumps(info)))
    db.executescript("""
        CREATE TABLE observations(region TEXT,frame INTEGER PRIMARY KEY,t_s REAL,x1 REAL,y1 REAL,
          x2 REAL,y2 REAL,score REAL,side INTEGER,reason TEXT,spacing_px REAL);
        CREATE TABLE decisions(frame INTEGER REFERENCES observations,policy TEXT,elapsed_s REAL,
          ratio REAL,movement REAL,reason TEXT,issued INTEGER,PRIMARY KEY(frame,policy)) WITHOUT ROWID;
    """)
    # Pass every decoded image through the same iterator as the review. Select by ordinal.
    for i,img in decode(a.clip,range(len(pts)),stop):
        if i<SEED or (i-SEED)%STRIDE:
            continue
        gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        if i==SEED:
            patches=[gray[y-14:y+14,x-14:x+14].copy() for x,y in CENTERS]
            row=(*CENTERS[0],*CENTERS[1],None,28,'observed',dist(*CENTERS))
        else:
            row=locate(gray,patches,CROP)
        db.execute('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?)',('entire',i,pts[i],*row))
    rows=[r[1:] for r in db.execute('SELECT * FROM observations ORDER BY frame')]
    if [r[0] for r in rows]!=list(range(SEED,len(pts),STRIDE)):
        raise ValueError('missing opportunities')
    for policy in POLICIES:
        db.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',
                       ((step[0],policy,*step[1:]) for step in screen(rows,policy)))
    print(len(rows)-1,'post-seed slots,',len(catalog(db)),'unique observed proposals')


def inspect(a,src,stop):
    hashes=json.loads(src.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
    if digest(a.clip)!=hashes['clip']:
        raise ValueError('clip changed')
    a.sheets.mkdir()
    items=catalog(src)
    lookup={e[0]:(i,*e[1:]) for i,e,_ in items}
    n=json.loads(src.execute("SELECT value FROM meta WHERE key='settings'").fetchone()[0])['frames']
    canvas=np.zeros((840,1280,3),np.uint8)
    for frame,img in decode(a.clip,range(n),stop):
        if frame not in lookup:
            continue
        i,x,y,u,v=lookup[frame]
        for p,q in [(x,y),(u,v)]:
            cv2.circle(img,(round(p),round(q)),max(6,round((u-x)*.13)),(0,235,250),1,cv2.LINE_AA)
        l=min(max(round((x+u)/2)-160,0),160)
        t=min(max(round((y+v)/2)-74,0),204)
        row=(i-1)%20//4*168
        col=(i-1)%4*320
        canvas[row+20:row+168,col:col+320]=img[t:t+148,l:l+320]
        cv2.putText(canvas,str(i),(col+8,row+15),0,.46,(230,230,230),1,cv2.LINE_AA)
        if i%20==0 or i==len(items):
            ok,b=cv2.imencode('.png',canvas)
            if not ok:
                raise ValueError('cannot encode review')
            with (a.sheets/f'page-{(i-1)//20+1}.png').open('xb') as f:
                f.write(b.tobytes())
            canvas.fill(0)


def counts(src,labels):
    marks=read_verdicts(src,labels)
    for policy in POLICIES:
        c=Counter()
        for i,reason,emit,base in src.execute("""SELECT a.frame,a.reason,a.issued,b.issued
               FROM decisions a JOIN decisions b USING(frame)
               WHERE a.policy=? AND b.policy='restart_only' AND a.frame>? ORDER BY a.frame""",(policy,SEED)):
            verdict=marks.get(('entire',i))
            if (emit or base) and not verdict:
                raise ValueError('unreviewed release')
            c['scheduled']+=1
            if emit:
                c[verdict]+=1
                c['issued']+=1
                c['restarts']+=reason=='restarted'
            else:
                c[reason]+=1
            if emit!=base:
                c[('new_' if emit else 'lost_')+verdict]+=1
        fields='scheduled issued both wrong uncertain restarts new_both new_wrong new_uncertain lost_both lost_wrong lost_uncertain absent weak ambiguous pending scale_rejected weak_score jump'
        yield dict(policy=policy,reviewed=len(marks),**{k:c[k] for k in fields.split()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('clip','output','sheets'):
        p.add_argument(name,type=Path)
    p.add_argument('--labels',type=Path)
    p.add_argument('--csv',type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if bool(a.labels)!=bool(a.csv):
        p.error('supply labels and CSV together')
    cv2.setNumThreads(1)
    files={k:Path(__file__).with_name(k+'.py') for k in
          ('continuous_pair','intake_spacing','relock_transfer','relock_inspect','sunset_check')}
    files.update(clip=a.clip)
    if a.labels is None:
        create(a,'sunset_check_v1',files,lambda db,stop:gather(a,db,stop))
    from .frozen_pairs import timestamp_stop
    timestamp_stop(a)
    src=sqlite3.connect(a.output.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        meta={k:json.loads(v) for k,v in src.execute('SELECT * FROM meta')}
        if meta['study']!='sunset_check_v1' or meta['hashes']!={k:digest(v) for k,v in files.items()}:
            raise ValueError('input drift')
        if a.labels is None:
            inspect(a,src,lambda:timestamp_stop(a))
        else:
            rows=list(counts(src,a.labels))
            with a.csv.open('x',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
                w.writeheader()
                w.writerows(rows)
            with a.csv.with_suffix('.local.json').open('x') as f:
                json.dump(dict(version=1,source=digest(a.output),review=digest(a.labels),
                               summary=digest(a.csv)),f)
    finally:
        src.close()


if __name__=='__main__':
    main()
