"""Retrospective scale checks between the last good pair and a proposed restart."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone
import json
from math import isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from .field_scale import digest
from . import relock_trial as original

RATIOS={'restart':None,'ratio110':1.1,'ratio125':1.25,'ratio150':1.5,'ratio200':2.}
DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE outcomes(clip TEXT,scene TEXT,method TEXT,frame INTEGER,t_s REAL,spacing_px REAL,
 elapsed_s REAL,ratio REAL,streak INTEGER,status TEXT,emitted INTEGER,review TEXT,
 PRIMARY KEY(clip,scene,method,frame)) WITHOUT ROWID;
"""


def guarded(rows,scene,limit):
    if limit is not None and (not isfinite(limit) or limit<1):
        raise ValueError('invalid scale limit')
    last=prior=previous_time=None
    streak=0
    for frame,t,x,y,u,v,score,side,reason,d in rows:
        if (not isfinite(t) or previous_time is not None and previous_time>=t or
                (d is None)!=(reason!='observed') or d is not None and (not isfinite(d) or d<=0)):
            raise ValueError('bad observation')
        previous_time=t
        if scene=='masked' and 15<=t<16.5:
            d,reason=None,'masked'
        elapsed=None if last is None else t-last[0]
        ratio=None
        if d is None:
            prior=None
            streak=0
            state=reason
        else:
            now=(t,x,y,u,v,d)
            if last is None or elapsed<=1:
                state='accepted'
            else:
                ratio=max(d/last[-1],last[-1]/d)
                streak=streak+1 if original.compatible(prior,now) else 1
                if streak<3:
                    state='pending'
                elif limit is None or ratio<=limit:
                    state='restarted'
                else:
                    state='scale_rejected'
            prior=now
        emit=state in ('accepted','restarted')
        yield frame,t,d,elapsed,ratio,streak,state,int(emit)
        if emit:
            last=now
            streak=0


def load(file,clip):
    db=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if clip=='arrival':
            meta,table,reason,kind,keys='meta','observations','reason','relock_v1',original.SLOTS
        else:
            meta,table,reason,kind,keys='metadata','samples','feature_status','intake_spacing_v1',range(360,1080,3)
        info={k:json.loads(v) for k,v in db.execute('SELECT * FROM '+meta)}
        if info['study']!=kind:
            raise ValueError('incorrect source')
        samples=list(db.execute(f"""SELECT frame,t_s,x1,y1,x2,y2,score,side,{reason},spacing_px
                                    FROM {table} ORDER BY frame"""))
        if [r[0] for r in samples]!=list(keys):
            raise ValueError('incomplete source')
        if clip=='arrival':
            for scene in original.SCENES:
                saved={(i,m):s for i,m,s in db.execute(
                     'SELECT frame,method,status FROM decisions WHERE scene=?',(scene,))}
                if saved!={(i,m):s for i,m,s in original.releases(samples,scene)}:
                    raise ValueError('baseline changed')
        return info,samples
    finally:
        db.close()


def labels(path,frames):
    with path.open(newline='') as f:
        result={}
        for row in csv.DictReader(f,strict=True):
            k=int(row['frame'])
            if k in result or k not in frames or row['verdict'] not in ('both','wrong','uncertain'):
                raise ValueError('invalid review')
            result[k]=row['verdict']
        return result


def compare(db,clip,rows,hand):
    for scene in original.SCENES:
        frozen={(i,m):s for i,m,s in original.releases(rows,scene)}
        for method,limit in RATIOS.items():
            count=Counter()
            for row in guarded(rows,scene,limit):
                frame,t,d,elapsed,ratio,streak,state,emit=row
                checked=hand.get(frame)
                if method=='restart' and state!=frozen[frame,'restart']:
                    raise ValueError('restart control differs')
                db.execute('INSERT INTO outcomes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (clip,scene,method,*row,checked))
                if clip=='arrival' and frame==original.SLOTS.start:
                    continue
                count['scheduled']+=1
                count['emitted']+=emit
                count['restarts']+=state=='restarted'
                count['rejected']+=state=='scale_rejected'
                count['masked']+=state=='masked'
                count['pending']+=state=='pending'
                if checked in ('both','wrong'):
                    count[checked]+=1
                    count['issued_'+checked]+=emit
                if state=='restarted':
                    count['start_'+(checked or 'unknown')]+=1
                if emit and frozen[frame,'timeout']!='accepted':
                    count['extra']+=1
                    count['extra_unreviewed']+=checked is None
            fields=('scheduled','emitted','restarts','rejected','pending','masked','both','issued_both',
                    'wrong','issued_wrong','start_both','start_wrong','start_unknown','start_uncertain',
                    'extra','extra_unreviewed')
            yield dict(clip=clip,scene=scene,method=method,**{k:count[k] for k in fields})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('arrival','arrival_marks','departure','departure_marks','database','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    def stop():
        if any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir]):
            raise InterruptedError('stop requested')
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite' or a.summary.suffix!='.csv'):
        p.error('fresh SQLite and CSV required')
    stop()
    info=dict(study='pregap_v1',limits=RATIOS,created=datetime.now(timezone.utc).isoformat(),
        inputs={k:digest(getattr(a,k)) for k in ('arrival','arrival_marks','departure','departure_marks')},
        code={p.name:digest(p) for p in (Path(__file__),Path(original.__file__),Path(original.frozen.__file__))})
    results=[]
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'replayed.sqlite'
        db=sqlite3.connect(path)
        try:
            db.executescript('PRAGMA user_version=1;'+DDL)
            for clip in ('arrival','departure'):
                stop()
                info[clip],rows=load(getattr(a,clip),clip)
                hand=labels(getattr(a,clip+'_marks'),{r[0] for r in rows})
                results.extend(compare(db,clip,rows,hand))
            db.executemany('INSERT INTO meta VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            db.commit()
            if (db.execute('PRAGMA quick_check').fetchone()!=('ok',) or len(results)!=20 or
                    any(digest(getattr(a,k))!=v for k,v in info['inputs'].items())):
                raise ValueError('incomplete comparison or source change')
        finally:
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__=='__main__':
    main()
