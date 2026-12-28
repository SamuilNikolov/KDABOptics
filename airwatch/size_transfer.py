"""Evaluate the frozen real-clip apparent-size rules against synthetic slant range."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime,timezone
import json
from math import atan2,degrees,sin
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory

import numpy as np

from optics import lens_from_record
from . import field_scale
from .live_delivery import select_motion
from .view_votes import series_index

# Keep both camera layouts of an arrival in the same partition.
HOLDOUT={'arrival','raised','crossing','climb','roll42'}
SCHEMA="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE recordings(id INTEGER PRIMARY KEY,cohort TEXT,take_id INTEGER,profile TEXT,
 config TEXT,sky TEXT,aircraft TEXT,start_s REAL,seed TEXT,sha TEXT,trace TEXT,split TEXT,
 UNIQUE(cohort,take_id));
CREATE TABLE measurements(id INTEGER REFERENCES recordings,tick INTEGER,eye INTEGER,
 t_s REAL,status TEXT,slant_m REAL,aspect_deg REAL,zoom REAL,
 target_x REAL,target_y REAL,center_x REAL,center_y REAL,anchor_x REAL,anchor_y REAL,
 width_px REAL,height_px REAL,PRIMARY KEY(id,tick,eye)) WITHOUT ROWID;
CREATE TABLE trials(id INTEGER,eye INTEGER,focal TEXT,method TEXT,status TEXT,observed INTEGER,
 calibration INTEGER,evaluation INTEGER,
 PRIMARY KEY(id,eye,focal,method)) WITHOUT ROWID;
CREATE TABLE estimates(id INTEGER,tick INTEGER,eye INTEGER,focal TEXT,method TEXT,stage TEXT,
 factor REAL,estimated_m REAL,range_error_pct REAL,log_growth_error_per_s REAL,prior_tick INTEGER,
 PRIMARY KEY(id,tick,eye,focal,method),
 FOREIGN KEY(id,tick,eye) REFERENCES measurements,
 FOREIGN KEY(id,eye,focal,method) REFERENCES trials) WITHOUT ROWID;
"""


def zoom(t):
    return 1.+.073*sin(1.45*t)-.026*sin(2.62*t)


def recover(data,states):
    trace=defaultdict(dict)
    samples={}
    for row in data['samples']:
        slot=row['slot']
        samples[slot]=row
        for pred in row['group']:
            x=pred['prediction']
            trace[tuple(pred['key'])][slot]=dict(prediction=None if x is None else np.asarray(x))
    key,first=select_motion(trace)
    meta=dict(edge=data['summary']['edge'],cameras=data['cameras'])
    lenses=[lens_from_record(meta,i,True) for i in range(2)]
    for r in states:
        tick,t,status=r[:3]
        slot=45+tick*3
        if abs(slot/30.-t)>1.e-8:
            raise ValueError('unaligned time')
        pose=None if key is None or slot<first else trace[key].get(slot,{}).get('prediction')
        if (pose is None)!=(status=='missing'):
            raise ValueError('different optical eligibility')
        detection=None
        if status=='supported':
            sample=samples[slot]
            original=next(o for o in sample['group'] if tuple(o['key'])==key)
            if original['matched']:
                detection=[next(d for d in side if d['track']==k)
                           for side,k in zip(sample['views'],key,strict=True)]
            else:
                status='no_current_pair'
        # The selected track, time and raw dimensions are fixed before consulting truth.
        xyz=np.asarray(r[3:6],float)
        v=np.asarray(r[6:9],float)
        for eye,lens in enumerate(lenses):
            vec=lens.eye-xyz
            distance=float(np.linalg.norm(vec))
            angle=degrees(atan2(v[0]*vec[1]-v[1]*vec[0],v[0]*vec[0]+v[1]*vec[1]))
            target,_=lens.project(xyz)
            features=(None,)*6
            if detection is not None:
                d=detection[eye]
                features=(*d['center_px'],*d['anchor_px'],d['width_px'],d['height_px'])
            yield tick,eye,t,status,distance,angle,zoom(t),*map(float,target),*features


def evaluate(rows,focal,method):
    """Distance labels only provide a first-window factor and subsequent scoring."""
    valid=[r for r in rows if r[3]=='supported']
    if not valid:
        return ('no_pair',0,0,0),[]
    observations=[]
    for tick,eye,t,_,distance,angle,z,*coords in valid:
        w,h=coords[-2:]
        multiplier=1. if focal=='recorded' else z
        observations.append((tick,t,w*multiplier,h*multiplier,1000./distance))
    n=sum(r[1]<observations[0][1]+2. for r in observations)
    if n<5:
        return ('sparse',len(valid),n,0),[]
    out=[]
    for row in field_scale.measure(observations,method):
        tick,_,t,p,g,stage,factor,predicted,_,prior,_,_,_,growth=row
        estimate=1000./predicted if predicted is not None else None
        error=100.*(g/predicted-1.) if stage=='evaluation' else None
        out.append((tick,eye,focal,method,stage,factor,estimate,error,growth,prior))
    return ('ok' if n<len(valid) else 'short',len(valid),n,len(valid)-n),out


def run(grid,db,a,meta,stop):
    idx=0
    splits=defaultdict(set)
    for name,file,folder in [('original',a.original,a.first),('new',a.new,a.second)]:
        paths,hashes=series_index(file,folder,name,meta)
        source=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            for take,config,sky,profile,aircraft,start,seed,sha in grid.execute(
                    """SELECT take_id,config,sky,profile,aircraft,start_s,seed_hex,source_sha256
                    FROM cells WHERE cohort=? ORDER BY take_id""",(name,)):
                stop()
                idx+=1
                path=paths[name,sha]/profile/'motion.json'
                trace=field_scale.digest(path)
                if trace!=hashes[name,take]:
                    raise ValueError('trace changed')
                data=json.loads(path.read_bytes())
                split='held' if config in HOLDOUT else 'development'
                splits[seed,start].add(split)
                db.execute('INSERT INTO recordings VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (idx,name,take,profile,config,sky,aircraft,start,seed,sha,trace,split))
                states=source.execute("""SELECT tick,t_s,status,truth_e_m,truth_n_m,truth_u_m,
                    truth_ve_mps,truth_vn_mps,truth_vu_mps FROM states WHERE take_id=? ORDER BY tick""",(take,))
                rows=list(recover(data,states))
                if len(rows)!=262:
                    raise ValueError('wrong exposure count')
                db.executemany('INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               ((idx,*r) for r in rows))
                for eye in (0,1):
                    samples=[r for r in rows if r[1]==eye]
                    for focal in ('recorded','scaled'):
                        for method in field_scale.METHODS:
                            status,results=evaluate(samples,focal,method)
                            db.execute('INSERT INTO trials VALUES (?,?,?,?,?,?,?,?)',
                                       (idx,eye,focal,method,*status))
                            db.executemany('INSERT INTO estimates VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                                           ((idx,*r) for r in results))
                if idx%10==0:
                    print('Checked',idx,'of 110',flush=True)
        finally:
            source.close()
        if field_scale.digest(file)!=meta['sha256'][name]:
            raise ValueError('source changed during run')
    if len(splits)!=9 or any(len(s)!=1 for s in splits.values()):
        raise ValueError('split leakage')
    db.commit()

def middle(seq):
    data=list(seq)
    return round(median(data),6) if data else None


def report(db):
    db.row_factory=sqlite3.Row
    for spec in db.execute("""SELECT DISTINCT profile,split,eye,focal,method
             FROM trials JOIN recordings USING(id) ORDER BY 1,2,3,4,5"""):
        p,s,i,z,m=spec
        trials=list(db.execute("""SELECT t.*,seed,start_s FROM trials t JOIN recordings USING(id)
                                 WHERE profile=? AND split=? AND eye=? AND focal=? AND method=?""",tuple(spec)))
        data=list(db.execute("""SELECT e.*,seed,start_s,aspect_deg,slant_m,zoom FROM estimates e
            JOIN measurements USING(id,tick,eye) JOIN recordings USING(id)
            WHERE profile=? AND split=? AND eye=? AND focal=? AND method=? AND stage='evaluation'""",tuple(spec)))
        if len(data)!=sum(r['evaluation'] for r in trials):
            raise ValueError('different evaluation table')
        per_pass=defaultdict(list)
        for r in data:
            per_pass[r['seed'],r['start_s']].append(abs(r['range_error_pct']))
        row=dict(spec)
        row.update(recordings=len(trials),scheduled=131*len(trials),observed=sum(r['observed'] for r in trials),
                   no_pair=sum(r['status']=='no_pair' for r in trials),
                   sparse=sum(r['status']=='sparse' for r in trials),short=sum(r['status']=='short' for r in trials),
                   evaluated_recordings=sum(r['status']=='ok' for r in trials),
                   passages=len({(r['seed'],r['start_s']) for r in trials}),
                   evaluated_passages=len(per_pass),evaluation=len(data),
                   median_abs_pct=middle(abs(r['range_error_pct']) for r in data),
                   median_signed_pct=middle(r['range_error_pct'] for r in data),
                   passage_median_abs_pct=middle(median(v) for v in per_pass.values()),
                   intervals=sum(r['prior_tick'] is not None for r in data),
                   median_growth_abs_per_s=middle(abs(r['log_growth_error_per_s']) for r in data
                                                  if r['log_growth_error_per_s'] is not None))
        for tag,rows in [('broadside',[r for r in data if 60<=abs(r['aspect_deg'])<=120]),
                         ('oblique',[r for r in data if not 60<=abs(r['aspect_deg'])<=120])]:
            row[tag]=len(rows)
            row[tag+'_abs_pct']=middle(abs(r['range_error_pct']) for r in rows)
        yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('grid','original','first','new','second','database','summary'):
        p.add_argument(name,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or a.until and a.until.tzinfo is None):
        p.error('use fresh paths and include an offset for any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [a.database.parent,*a.stop_dir])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'size.sqlite'
        db=sqlite3.connect(path)
        grid=sqlite3.connect(a.grid.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.executescript('PRAGMA user_version=1;PRAGMA foreign_keys=ON;'+SCHEMA)
            meta={k:json.loads(v) for k,v in grid.execute('SELECT * FROM metadata')}
            if meta['protocol']!='weather_crossover_v1':
                raise ValueError('wrong source')
            modules=[Path(__file__),Path(field_scale.__file__),Path(__file__).with_name('live_delivery.py'),
                     Path(__file__).with_name('view_votes.py'),Path(__file__).resolve().parents[1]/'optics.py']
            info=dict(study='size_transfer_v1',grid=field_scale.digest(a.grid),source=meta,
                      code={k.name:field_scale.digest(k) for k in modules},held=sorted(HOLDOUT),
                      units='m, s, px, deg, percent, natural log per second',
                      created_utc=datetime.now(timezone.utc).isoformat())
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            run(grid,db,a,meta,stop)
            stop()
            rows=list(report(db))
            if (len(rows)!=96 or db.execute('PRAGMA quick_check').fetchone()[0]!='ok'
                    or db.execute('PRAGMA foreign_key_check').fetchone()
                    or field_scale.digest(a.grid)!=info['grid']):
                raise ValueError('incomplete or changed source')
        finally:
            grid.close()
            db.close()
        stop()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Verified',len(rows),'size summaries')


if __name__=='__main__':
    main()
