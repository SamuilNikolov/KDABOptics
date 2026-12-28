"""Keep the original real-clip candidates and test an explicit loss-of-lock policy."""
import argparse
import csv
from datetime import datetime,timezone
import json
from math import isfinite
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from . import field_scale


def screen(observations):
    """Stop releasing feature measurements after a full second without a match."""
    last=None
    previous=None
    for frame,t,raw,reason in observations:
        if (not isfinite(t) or previous is not None and t<=previous
                or (raw is not None)!=(reason=='observed') or raw is not None and not raw>0):
            raise ValueError('inconsistent measurements')
        previous=t
        if raw is None:
            yield frame,None,reason
        elif last is not None and t-last>1.:
            yield frame,None,'lost_lock'
        else:
            last=t
            yield frame,raw,'accepted'


def process(db,raw):
    raw.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in raw.execute('SELECT * FROM metadata')}
    if meta['study']!='intake_spacing_v1':
        raise ValueError('wrong source')
    observations=list(raw.execute('SELECT * FROM samples ORDER BY frame'))
    if [r['frame'] for r in observations]!=list(range(360,1080,3)):
        raise ValueError('expected the entire interval')
    checked=list(screen((r['frame'],r['t_s'],r['spacing_px'],r['feature_status']) for r in observations))
    db.executemany('INSERT INTO reviewed VALUES (?,?,?)',checked)
    for policy in ('original','timeout'):
        values=[]
        for r,(_,passed,_) in zip(observations,checked,strict=True):
            feature=r['spacing_px'] if policy=='original' else passed
            if r['box_status']=='detected':
                values.append((r['frame'],r['t_s'],r['width_px'],r['height_px'],feature))
        for method in field_scale.METHODS:
            rows=list(field_scale.measure(values,method))
            if policy=='original':
                archived=raw.execute('SELECT * FROM series WHERE method=? ORDER BY frame',(method,))
                if any(tuple(prior)!=current for prior,current in zip(archived,rows,strict=True)):
                    raise ValueError('original comparison changed')
            db.executemany('INSERT INTO comparisons VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           ((policy,*x) for x in rows))
            yield dict(policy=policy,scheduled=len(checked),missing_box=len(checked)-len(rows),
                       raw_features=sum(r['spacing_px'] is not None for r in observations),
                       timed_out=sum(x[2]=='lost_lock' for x in checked) if policy=='timeout' else 0,
                       **field_scale.summarize(rows))


def check(path):
    with path.open(newline='') as f:
        data=list(csv.DictReader(f,strict=True))
    if (len(data)!=12 or {(r['policy'],r['method']) for r in data}!=
            {(p,m) for p in ('original','timeout') for m in field_scale.METHODS}):
        raise ValueError('incomplete comparisons')
    for row in data:
        s={k:int(v) for k,v in row.items() if k in ('frames','scheduled','missing_box','calibration',
             'raw_features','timed_out','evaluation','intervals','opposite_sign','unpaired','over5_pct_count')}
        if (min(s.values())<0 or s['scheduled']!=240 or s['frames']+s['missing_box']!=240
                or s['frames']!=s['calibration']+s['evaluation']+s['unpaired']
                or s['raw_features']-s['timed_out']!=s['calibration']+s['evaluation']
                or not s['opposite_sign']<=s['intervals']<=s['evaluation']
                or s['over5_pct_count']>s['evaluation']
                or row['policy']=='original' and s['timed_out']):
            raise ValueError('inconsistent exposure counts')
        for k,v in row.items():
            if k not in ('policy','method') and (not isfinite(float(v)) or k!='bias_pct' and float(v)<0):
                raise ValueError('invalid measurement')
    return len(data)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('original','database','summary'):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv' or (a.database.parent/'STOP').exists()):
        p.error('stopped or invalid output path')
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'review.sqlite'
        local=Path(tmp)/'summary.csv'
        db=sqlite3.connect(path)
        src=sqlite3.connect(a.original.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            db.executescript('''PRAGMA user_version=1;
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE reviewed(frame INTEGER PRIMARY KEY,spacing_px REAL,status TEXT);
            CREATE TABLE comparisons(policy TEXT,frame INTEGER,method TEXT,t_s REAL,feature_estimate_px REAL,
              reference_px REAL,stage TEXT,factor REAL,predicted_px REAL,error_pct REAL,
              prior INTEGER,dt_s REAL,growth_per_s REAL,reference_per_s REAL,error_per_s REAL,
              PRIMARY KEY(policy,frame,method)) WITHOUT ROWID;''')
            info=dict(study='intake_timeout_v1',created_utc=datetime.now(timezone.utc).isoformat(),
                source=field_scale.digest(a.original),maximum_gap_s=1.,
                code=field_scale.digest(Path(__file__)),methods=field_scale.digest(Path(field_scale.__file__)))
            db.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in info.items()])
            rows=list(process(db,src))
            db.commit()
            if db.execute('PRAGMA quick_check').fetchone()!=('ok',) or field_scale.digest(a.original)!=info['source']:
                raise ValueError('changed input or invalid database')
        finally:
            db.close()
            src.close()
        with local.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        print('Verified',check(local),'feature summaries')
        if a.summary.exists() or a.database.exists():
            raise FileExistsError('choose fresh paths')
        path.rename(a.database)
        local.rename(a.summary)


if __name__=='__main__':
    main()
