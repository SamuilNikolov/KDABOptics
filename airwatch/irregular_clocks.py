"""Conditional timing stress test on the archived exact-image paired histories."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import random
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory

from . import elapsed_transfer as timing
from .frame_witness import classify,digest

SCENES=('regular','irregular','blackout','wall_reset','timer_reset','pulse_drift','shared_bias','dual_reset')
SEED=904183
SCHEMA="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY,block INTEGER,view INTEGER,mode TEXT,
                  seed_hex TEXT,timing_seed INTEGER,UNIQUE(block,view,mode));
CREATE TABLE inputs(run INTEGER REFERENCES runs,draw INTEGER,packet INTEGER,
 exposure_s REAL,slot INTEGER,ordinal INTEGER,timer_s REAL,wall_s REAL,
 pulse_s REAL,observed INTEGER,age_s REAL,availability TEXT,
 PRIMARY KEY(run,draw,packet)) WITHOUT ROWID;
CREATE TABLE trials(run INTEGER REFERENCES runs,draw INTEGER,scene TEXT,method TEXT,
 early INTEGER,late INTEGER,outside INTEGER,absent INTEGER,low_m REAL,high_m REAL,
 control TEXT,minus25 TEXT,plus25 TEXT,minus40 TEXT,plus40 TEXT,
 PRIMARY KEY(run,draw,scene,method)) WITHOUT ROWID;
CREATE VIEW outcomes AS SELECT * FROM trials JOIN runs ON run=id;
"""


def instrument(rows,marks,rng):
    """Keep queried source exposures. Thin only the intervening slots in the ordinal."""
    drift=rng.uniform(-.0003,.0003)
    epoch=rng.uniform(20.,200.)
    ordinal=prior=0
    for i,(r,m) in enumerate(zip(rows,marks,strict=True)):
        t=r['exposure_s']
        slot=round(t*30)
        if (slot<=prior or abs(slot/30.-t)>1.e-7 or m['slot']!=slot or m['exposure_s']!=t
                or r['packet']!=i or m['packet']!=i or r['draw']!=m['draw']
                or r['run']!=m['run'] or r['status'] not in ('usable','unprocessed','dropped','no_fix')
                or r['status']=='usable' and (r['completion_s'] is None or not r['forward_mps']>0.)):
            raise ValueError('unmatched or unsupported observation')
        ordinal+=1+sum(rng.random()>=.20 for _ in range(prior+1,slot))
        prior=slot
        timer=epoch+t*(1.+drift)+rng.uniform(-.0005,.0005)
        pulse=t+rng.uniform(-timing.TOL,timing.TOL)
        yield (r['run'],r['draw'],i,t,slot,ordinal,timer,m['reading_s'],pulse,
               int(rng.random()>=.25),m['age_reading_s'],r['status'])


def observation(sample,scene):
    if scene not in SCENES:
        raise ValueError('unknown scenario')
    _,_,_,t,slot,ordinal,timer,wall,pulse,observed,_,_=sample
    if scene=='regular':
        ordinal=slot
    if scene=='pulse_drift':
        pulse+=min(.6,max(0.,t-6.)*.1)
    if scene=='shared_bias':
        wall+=.6
        pulse+=.6
    if t>=11.5 and scene in ('blackout','wall_reset','timer_reset','dual_reset'):
        observed=False
        if scene in ('wall_reset','dual_reset'):
            wall-=.6
        if scene in ('timer_reset','dual_reset'):
            timer-=.6
    return timing.Reading(wall,ordinal,timer,pulse if observed else None)


def evaluate(rows,inputs,scene):
    # Only an available camera outcome contributes a time observation. A dropped
    # radio message does not erase the camera reading.
    items=[(r,s) for r,s in zip(rows,inputs,strict=True) if r['completion_s'] is not None]
    clocks=list(timing.transfer(observation(s,scene) for _,s in items))
    for method in timing.RULES:
        early=outside=absent=0
        late=[]
        for ((r,s),options) in zip(items,clocks,strict=True):
            if r['status']!='usable':
                continue
            value=options[method]
            if value is None:
                absent+=1
                continue
            low,high=value
            outside+=int(not low-1.e-8<=r['exposure_s']<=high+1.e-8)
            if r['packet']<5:
                early+=1
                continue
            v=r['forward_mps']
            d=r['along_residual_m']
            age=s[10]
            snap=r['snapshot_s']
            late.append((d+v*(low-snap+age-.05),d+v*(high-snap+age+.05)))
        if early<3 or len(late)<3:
            lo=hi=None
            labels=['missing']*5
        else:
            lo,hi=map(median,zip(*late))
            labels=[classify(lo,hi,shift) for shift in (0,-25,25,-40,40)]
        yield (scene,method,early,len(late),outside,absent,lo,hi,*labels)


def generate(source,base,out,stop):
    source.row_factory=base.row_factory=sqlite3.Row
    for run,block,view,mode,seed in source.execute("SELECT * FROM runs ORDER BY id"):
        stop()
        sub=SEED+100*block+view
        out.execute('INSERT INTO runs VALUES (?,?,?,?,?,?)',(run,block,view,mode,seed,sub))
        rng=random.Random(sub)
        records=list(source.execute("""SELECT * FROM packets WHERE run=? AND policy='exact'
                                    ORDER BY draw,packet""",(run,)))
        marks=list(base.execute("SELECT * FROM marks WHERE run=? ORDER BY draw,packet",(run,)))
        ref=list(base.execute("""SELECT * FROM decisions WHERE run=? AND scene='nominal'
                 AND method='tag' ORDER BY draw""",(run,)))
        if (len(records),len(marks),len(ref))!=(2560,2560,256):
            raise ValueError('missing observations')
        for draw in range(256):
            these=slice(10*draw,10*draw+10)
            rows=records[these]
            inputs=list(instrument(rows,marks[these],rng))
            if rows[0]['draw']!=draw or rows[-1]['draw']!=draw or ref[draw]['draw']!=draw:
                raise ValueError('unmatched draw')
            out.executemany('INSERT INTO inputs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',inputs)
            for scene in SCENES:
                trials=list(evaluate(rows,inputs,scene))
                if scene=='regular':
                    r=trials[0]
                    b=ref[draw]
                    if (r[8]!=b['control'] or r[8]!='missing' and
                            max(abs(r[6]-b['low_m']),abs(r[7]-b['high_m']))>1.e-6):
                        raise ValueError('exposure comparison changed')
                out.executemany('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                ((run,draw,*r) for r in trials))
        out.commit()
        if run%3==0:
            print('Verified run',run,flush=True)

def report(out):
    for row in out.execute("""SELECT mode,scene,method,count(*) AS scheduled,
      sum(early<3) AS early_short,sum(early>=3 AND late<3) AS late_short,
      sum(control!='missing') AS usable,sum(control='inside') AS inside,
      sum(control='unresolved') AS unresolved,sum(control IN ('ahead','behind')) AS false_direction,
      sum(control!='missing' AND outside>0) AS bad_clock,sum(outside) AS outside_samples,
      sum(early+late) AS timed_samples,sum(absent) AS abstained_samples,
      sum(minus25='behind') AS minus25,sum(plus25='ahead') AS plus25,
      sum(minus40='behind') AS minus40,sum(plus40='ahead') AS plus40,
      sum(minus40='ahead' OR plus40='behind') AS reversed40,
      round(avg(high_m-low_m),5) AS mean_span_m,
      round(avg(abs((high_m+low_m)/2.)),5) AS midpoint_mae_m
      FROM outcomes GROUP BY mode,scene,method ORDER BY 1,2,3"""):
        yield dict(row)


def build(a,stop):
    stop()
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        path=Path(tmp)/'timing.sqlite'
        db=sqlite3.connect(path)
        source=sqlite3.connect(a.clocks.resolve().as_uri()+'?mode=ro',uri=True)
        base=sqlite3.connect(a.witness.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.executescript('PRAGMA user_version=1;PRAGMA foreign_keys=ON;PRAGMA temp_store=FILE;'+SCHEMA)
            meta={k:json.loads(v) for k,v in base.execute('SELECT * FROM metadata')}
            if meta['study']!='frame_witness_v1' or meta['source']!=digest(a.clocks):
                raise ValueError('witness and clock data do not match')
            info=dict(study='elapsed_transfer_v1',created_utc=datetime.now(timezone.utc).isoformat(),
                seed=SEED,witness=digest(a.witness),input_metadata=meta,scenes=SCENES,methods=timing.RULES,
                code={p.name:digest(p) for p in (Path(__file__),Path(timing.__file__),
                      Path(__file__).with_name('frame_witness.py'))},
                mark_loss=.25,intermediate_drop=.20,timer_rate_limit=.0003,
                timer_read_error_s=.0005,pulse_error_s=timing.TOL,
                simulation={'blackout_s':11.5,'reset_s':-.6,'shared_s':.6,'ramp_per_s':.1})
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            generate(source,base,db,stop)
            stop()
            db.row_factory=sqlite3.Row
            rows=list(report(db))
            if (len(rows)!=3*len(SCENES)*len(timing.RULES) or any(r['scheduled']!=3072 for r in rows)
                    or db.execute('PRAGMA quick_check').fetchone()[0]!='ok'
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or digest(a.clocks)!=meta['source'] or digest(a.witness)!=info['witness']):
                raise ValueError('damaged or changed inputs')
        finally:
            db.close()
            source.close()
            base.close()
        stop()
        if a.output.exists():
            raise FileExistsError(a.output)
        path.rename(a.output)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Verified',len(rows),'timing summaries')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('clocks','witness','output','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.output.exists() or a.summary.exists() or a.output.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        p.error('choose fresh SQLite and CSV paths and include offset for a deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [*a.stop_dir,a.output.parent])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    build(a,stop)


if __name__=='__main__':
    main()
