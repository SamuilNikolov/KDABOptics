"""Hypothetical exposure witnesses on fixed, already-associated 1 Hz optical histories."""
import argparse
import csv
from datetime import datetime,timezone
from hashlib import file_digest
import json
from math import isfinite
from pathlib import Path
import random
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory

import numpy as np

SCENES=('nominal','completion','fixed600','step_dropout','index_dropout','joint_dropout','shared600')
METHODS=('tag','direct','hold','index','agree')
SEED=674045
MAX_GAP=3.2
TOL=.010
DRIFT=.002
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY,block INTEGER,view INTEGER,mode TEXT);
CREATE TABLE marks(run INTEGER,draw INTEGER,packet INTEGER,slot INTEGER,
 exposure_s REAL,reading_s REAL,age_reading_s REAL,reference_s REAL,present INTEGER,
 PRIMARY KEY(run,draw,packet)) WITHOUT ROWID;
CREATE TABLE decisions(run INTEGER,draw INTEGER,scene TEXT,method TEXT,
 early INTEGER,late INTEGER,held_count INTEGER,disagreements INTEGER,violated INTEGER,
 low_m REAL,high_m REAL,control TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(run,draw,scene,method)) WITHOUT ROWID;
"""


def digest(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def witness(samples):
    """Input is (sequence seconds, local stamp, independent mark or None), in arrival order."""
    last=None
    previous=None
    for seq,tag,mark in samples:
        if (not isfinite(seq) or (previous is not None and seq<=previous)
                or not isfinite(tag) or mark is not None and not isfinite(mark)):
            raise ValueError('invalid frame timing')
        previous=seq
        choices=dict.fromkeys(METHODS)
        choices['tag']=(tag-.020,tag+.020)
        conflict=False
        if mark is not None:
            last=seq,tag,mark
            for k in METHODS[1:]:
                choices[k]=(mark-TOL,mark+TOL)
        elif last is not None and seq-last[0]<=MAX_GAP:
            base,reading,pulse=last
            dt=seq-base
            width=TOL+dt*DRIFT
            a=pulse+(tag-reading)
            b=pulse+dt
            choices['hold']=(a-width,a+width)
            choices['index']=(b-width,b+width)
            if abs(a-b)<=2.*width:
                # Never claim a narrower bound merely because two inputs agree.
                choices['agree']=(min(a,b)-width,max(a,b)+width)
            else:
                conflict=True
        yield choices,conflict


def change(mark,finish,scene):
    """Study interventions, applied outside the time-transfer rule."""
    if scene not in SCENES:
        raise ValueError('unknown scene')
    _,_,_,slot,t,tag,age,ref,present=mark
    seq=slot/30.
    if scene=='completion':
        tag+=finish-t
    if scene in ('fixed600','shared600'):
        tag+=.6
    if scene=='shared600':
        ref+=.6
    if scene.endswith('dropout') and t>=11.5:
        present=False
        if scene!='index_dropout':
            tag+=.6
        if scene!='step_dropout':
            seq+=.6
    return seq,tag,ref if present else None


def classify(lo,hi,shift):
    if lo+shift>=20.:
        return 'ahead'
    if hi+shift<=-20.:
        return 'behind'
    if lo+shift>-20. and hi+shift<20.:
        return 'inside'
    return 'unresolved'


def score(rows,marks,scene):
    # A missing image cannot supply the optical witness. A lost radio
    # report does not suppress the separate camera pulse.
    items=[(r,m) for r,m in zip(rows,marks,strict=True) if r['completion_s'] is not None]
    readings=[change(m,r['completion_s'],scene) for r,m in items]
    supplied=list(witness(readings))
    for method in METHODS:
        early=held=disagree=miss=0
        late=[]
        for (r,m),sample,(timing,conflict) in zip(items,readings,supplied,strict=True):
            if r['status']!='usable':
                continue
            disagree+=int(method=='agree' and conflict)
            bounds=timing[method]
            if bounds is None:
                continue
            low,high=bounds
            held+=int(sample[2] is None and method!='tag')
            # Exposure truth checks the interval only after the time rule.
            miss+=int(not low-1.e-8<=m[4]<=high+1.e-8)
            if r['packet']<5:
                early+=1
                continue
            v=r['forward_mps']
            d=r['along_residual_m']
            snap=r['snapshot_s']
            age=m[6]
            late.append((d+v*(low-snap+age-.05),d+v*(high-snap+age+.05)))
        if early>=3 and len(late)>=3:
            lo,hi=(median(column) for column in zip(*late))
            labels=[classify(lo,hi,s) for s in (0,-40,40)]
        else:
            lo=hi=None
            labels=['missing']*3
        yield (scene,method,early,len(late),held,disagree,miss,lo,hi,*labels)


def simulate(source,out,stop):
    # Reuse the original 40251 camera error and paired report-age readings.
    # New random draws are exclusively for optical marks and their loss.
    original=np.random.default_rng(40251).uniform(-.020,.020,(256,1))[:,0]
    source.row_factory=sqlite3.Row
    for run,block,view,mode in source.execute('SELECT id,block,view,mode FROM runs ORDER BY id'):
        stop()
        rng=random.Random(SEED+block*100+view)
        data=list(source.execute("""SELECT * FROM packets WHERE run=? AND policy='exact'
                                   ORDER BY draw,packet""",(run,)))
        expected=list(source.execute("""SELECT * FROM results WHERE run=? AND policy='exact'
                           AND clock='exposure' AND shift_m=0 ORDER BY draw""",(run,)))
        if len(data)!=2560 or len(expected)!=256:
            raise ValueError('incomplete source')
        results=[]
        all_marks=[]
        for draw in range(256):
            rows=data[draw*10:draw*10+10]
            marks=[]
            for j,r in enumerate(rows):
                if r['draw']!=draw or r['packet']!=j or r['status']=='unsupported':
                    raise ValueError('unsupported or unmatched input')
                t=r['exposure_s']
                tag=t+float(original[draw])
                age=(r['min_elapsed_s']+r['max_elapsed_s'])/2.-(tag-r['snapshot_s'])
                ref=t+rng.uniform(-TOL,TOL)
                marks.append((run,draw,j,round(t*30),t,tag,age,ref,int(rng.random()>=.25)))
            all_marks.extend(marks)
            for scene in SCENES:
                for row in score(rows,marks,scene):
                    if (scene,row[1])==('nominal','tag'):
                        b=expected[draw]
                        if (row[9]!=b['final'] or row[9]!='missing' and
                               max(abs(row[7]-b['lower_m']),abs(row[8]-b['upper_m']))>1.e-6):
                            raise ValueError('original exposure comparison changed')
                    results.append((run,draw,*row))
        out.executemany('INSERT INTO marks VALUES (?,?,?,?,?,?,?,?,?)',all_marks)
        out.executemany('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',results)
        out.execute('INSERT INTO runs VALUES (?,?,?,?)',(run,block,view,mode))

def report(out):
    for row in out.execute("""SELECT mode,scene,method,count(*),
        sum(control!='missing'),sum(early<3),sum(early>=3 AND late<3),
        sum(control='inside'),sum(control='unresolved'),sum(control IN ('ahead','behind')),
        sum(minus40='behind'),sum(plus40='ahead'),sum(minus40='ahead' OR plus40='behind'),
        sum(control!='missing' AND held_count>0),sum(disagreements>0),
        sum(control!='missing' AND violated>0)
        FROM decisions JOIN runs ON run=id GROUP BY mode,scene,method ORDER BY 1,2,3"""):
        yield dict(zip(('mode','scene','method','scheduled','usable','early_short','late_short',
                        'inside','unresolved','false_direction','minus40','plus40','reversed_direction',
                        'used_hold','disagreement','bad_time'),row,strict=True))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('database',type=Path)
    parser.add_argument('summary',type=Path)
    parser.add_argument('--stop-dir',action='append',default=[],type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat)
    a=parser.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        parser.error('choose new SQLite and CSV destinations and an offset on any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.database.parent])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'audit.sqlite'
        db=sqlite3.connect(path)
        source=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.executescript('PRAGMA user_version=1; PRAGMA temp_store=FILE;'+DDL)
            meta={k:json.loads(v) for k,v in source.execute('SELECT * FROM metadata')}
            if meta['protocol']!='paced_clocks_v1':
                raise ValueError('unrecognized source')
            info=dict(study='frame_witness_v1',created_utc=datetime.now(timezone.utc).isoformat(),
                      source=digest(a.source),source_metadata=meta,seed=SEED,
                      loss=.25,tolerance_s=TOL,drift=DRIFT,horizon_s=MAX_GAP,
                      code=digest(Path(__file__)),scenes=SCENES,methods=METHODS)
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            simulate(source,db,stop)
            db.commit()
            stop()
            rows=list(report(db))
            if (len(rows)!=105 or any(r['scheduled']!=3072 for r in rows)
                    or db.execute('PRAGMA quick_check').fetchone()!=('ok',)
                    or info['source']!=digest(a.source)):
                raise ValueError('invalid output')
        finally:
            source.close()
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Verified',len(rows),'witness groups')


if __name__=='__main__':
    main()
