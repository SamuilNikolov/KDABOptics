"""Leave-aircraft-out calibration and matched position, velocity, timing and noise diagnostics."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from . import directional_error as errors
from .frame_witness import classify,digest

DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE recordings(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,config TEXT,
 sky TEXT,profile TEXT,aircraft TEXT,start_s REAL,seed TEXT,sha TEXT,UNIQUE(cohort,take_id));
CREATE TABLE terms(id INTEGER REFERENCES recordings,draw INTEGER,packet INTEGER,
 status TEXT,center_m REAL,radius_m REAL,position_m REAL,speed_m REAL,
 report_m REAL,clock_m REAL,motion_m REAL,PRIMARY KEY(id,draw,packet)) WITHOUT ROWID;
CREATE TABLE estimates(id INTEGER REFERENCES recordings,draw INTEGER,method TEXT,
 early INTEGER,late INTEGER,low_m REAL,high_m REAL,
 PRIMARY KEY(id,draw,method)) WITHOUT ROWID;
CREATE TABLE offsets(profile TEXT,held_seed TEXT,held_half INTEGER,
 offset_m REAL,groups INTEGER,passages INTEGER,recordings INTEGER,draws INTEGER,
 PRIMARY KEY(profile,held_seed,held_half)) WITHOUT ROWID;
CREATE VIEW scores AS SELECT * FROM estimates JOIN recordings USING(id);
"""


def replay(db,grid,source,record,axis):
    idx,cohort,take,config,sky,profile,aircraft,start,seed,sha=record
    identity=source.execute("""SELECT trajectory,weather,profile,aircraft,seed_hex,s.input_sha256
            FROM source_pairs s JOIN takes ON id=take_id WHERE id=?""",(take,)).fetchone()
    if tuple(identity)!=(config,sky,profile,aircraft,seed,sha):
        raise ValueError('source pairing changed')
    data=list(source.execute("""SELECT o.*,s.along_error_m,s.along_speed_error_mps
           FROM observations o JOIN states s USING(take_id,tick)
           WHERE o.take_id=? ORDER BY draw,packet""",(take,)))
    expected=list(source.execute("""SELECT draw,lower_m,upper_m,decision FROM outcomes
       WHERE take_id=? AND method='paired' AND onset='none' AND shift_m=0 ORDER BY draw""",(take,)))
    labels=list(grid.execute("""SELECT draw,control,minus40,plus40 FROM draws
                 WHERE cohort=? AND take_id=? ORDER BY draw""",(cohort,take)))
    if (len(data),len(expected),len(labels))!=(2560,256,256):
        raise ValueError('incomplete exposure history')
    terms=[]
    intervals=[]
    for draw in range(256):
        early=0
        late=[]
        for j,r in enumerate(data[10*draw:10*draw+10]):
            status=r['status']
            if r['draw']!=draw or r['packet']!=j or status not in ('usable','dropped','missing','slow'):
                raise ValueError('unmatched or unsupported packet')
            pieces=(None,)*7
            if status=='usable':
                pieces=errors.components(r,axis)
                if j<5:
                    early+=1
                else:
                    late.append(pieces)
            terms.append((idx,draw,j,status,*pieces))
        for method in errors.RULES[:-1]:
            lo=hi=None
            if early>=3 and len(late)>=3:
                lo,hi=errors.summarize(late,method)
            intervals.append((idx,draw,method,early,len(late),lo,hi))
            if method=='paired':
                i,a,b,label=expected[draw]
                classified=['missing' if lo is None else classify(lo,hi,v) for v in (0,-40,40)]
                if (i!=draw or label!=classified[0] or tuple(labels[draw])!=(draw,*classified)
                        or (a is None)!=(lo is None)
                        or a is not None and max(abs(a-lo),abs(b-hi))>1.e-6):
                    raise ValueError('original estimates changed')
    db.executemany('INSERT INTO terms VALUES (?,?,?,?,?,?,?,?,?,?,?)',terms)
    db.executemany('INSERT INTO estimates VALUES (?,?,?,?,?,?,?)',intervals)


def calibrate(db):
    train=list(db.execute("""SELECT profile,seed,start_s,id,draw,(low_m+high_m)*.5 FROM scores
                       WHERE method='paired' AND low_m IS NOT NULL"""))
    for profile,seed in db.execute('SELECT DISTINCT profile,seed FROM recordings'):
        for half in (0,1):
            offset=errors.training_offset(train,profile,seed,half)
            db.execute('INSERT INTO offsets VALUES (?,?,?,?,?,?,?,?)',(profile,seed,half,*offset))
    db.execute("""INSERT INTO estimates
        SELECT id,draw,'held_out',early,late,low_m-offset_m,high_m-offset_m
        FROM scores s JOIN offsets f ON s.profile=f.profile AND s.seed=f.held_seed
          AND s.draw/128=f.held_half WHERE method='paired'""")


def report(db):
    db.row_factory=sqlite3.Row
    for model in ('bundled','guarded'):
        for rule in errors.RULES:
            yield from grouped(db,model,rule)


def grouped(db,profile,method):
    groups=defaultdict(list)
    for r in db.execute("""SELECT * FROM scores WHERE profile=? AND method=?
                         ORDER BY id,draw""",(profile,method)):
        for label,key in [('all','all'),('aircraft',r['aircraft']),('sky',r['sky'])]:
            groups[r['profile'],r['method'],label,key].append(r)
    for (model,method,group,value),records in sorted(groups.items()):
        valid=[r for r in records if r['low_m'] is not None]
        centers=[(r['low_m']+r['high_m'])/2. for r in valid]
        def avg(seq):
            return round(sum(seq)/len(valid),6) if valid else None
        out=dict(profile=model,method=method,grouping=group,value=value,
                 recordings=len({r['id'] for r in records}),
                 passages=len({(r['seed'],r['start_s']) for r in records}),
                 supported_passages=len({(r['seed'],r['start_s']) for r in valid}),
                 scheduled=len(records),usable=len(valid),
                 early_short=sum(r['early']<3 for r in records),
                 late_short=sum(r['early']>=3 and r['late']<3 for r in records),
                 bias_m=avg(centers),mae_m=avg(map(abs,centers)),
                 span_m=avg(r['high_m']-r['low_m'] for r in valid),
                 inside=sum(r['low_m']>-20 and r['high_m']<20 for r in valid),
                 ahead=sum(r['low_m']>=20 for r in valid),
                 behind=sum(r['high_m']<=-20 for r in valid))
        for shift in errors.OFFSETS:
            out['minus'+str(shift)]=sum(r['high_m']-shift<=-20 for r in valid)
            out['plus'+str(shift)]=sum(r['low_m']+shift>=20 for r in valid)
        yield out

def build(a,stop):
    stop()
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        path=Path(tmp)/'bias.sqlite'
        db=sqlite3.connect(path)
        grid=sqlite3.connect(a.grid.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.executescript('PRAGMA user_version=1; PRAGMA foreign_keys=ON;'+DDL)
            meta={k:json.loads(v) for k,v in grid.execute('SELECT * FROM metadata')}
            if meta['protocol']!='weather_crossover_v1':
                raise ValueError('wrong weather grid')
            info=dict(study='directional_error_v1',created_utc=datetime.now(timezone.utc).isoformat(),
                      grid=digest(a.grid),metadata=meta,rules=errors.RULES,shifts_m=errors.OFFSETS,
                      coverage='three each window',fold='seed + draw half',units='m',
                      code={p.name:digest(p) for p in (Path(__file__),Path(errors.__file__),
                           Path(__file__).with_name('frame_witness.py'))})
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            idx=0
            for cohort,file in [('original',a.original),('new',a.new)]:
                if digest(file)!=meta['sha256'][cohort]:
                    raise ValueError('changed observations')
                source=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
                source.row_factory=sqlite3.Row
                try:
                    axis=meta['sources'][cohort]['runway_axis_enu']
                    for cell in grid.execute("""SELECT cohort,take_id,config,sky,profile,aircraft,start_s,
                            seed_hex,source_sha256 FROM cells WHERE cohort=? ORDER BY take_id""",(cohort,)):
                        stop()
                        idx+=1
                        db.execute('INSERT INTO recordings VALUES (?,?,?,?,?,?,?,?,?,?)',(idx,*cell))
                        replay(db,grid,source,(idx,*cell),axis)
                finally:
                    source.close()
                if digest(file)!=meta['sha256'][cohort]:
                    raise ValueError('input changed while scoring')
                print('Verified',idx,'recordings',flush=True)
            stop()
            calibrate(db)
            db.commit()
            if (idx!=110 or db.execute('SELECT count(*) FROM estimates').fetchone()[0]!=110*256*8
                    or db.execute('PRAGMA quick_check').fetchone()[0]!='ok'
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or digest(a.grid)!=info['grid']):
                raise ValueError('missing or invalid outcomes')
            rows=list(report(db))
            if len(rows)!=176:
                raise ValueError('incomplete report')
        finally:
            db.close()
            grid.close()
        stop()
        if a.output.exists():
            raise FileExistsError(a.output)
        path.rename(a.output)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Scored',len(rows),'directional summaries')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('grid','original','new','output','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.output.exists() or a.summary.exists() or a.output.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        p.error('choose fresh SQLite and CSV paths and an offset for any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    build(a,stop)


if __name__=='__main__':
    main()
