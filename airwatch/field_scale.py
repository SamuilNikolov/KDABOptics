"""Check whether automatic box growth follows measured wheel separation in a real clip."""
import argparse
from bisect import bisect_left
import csv
from datetime import datetime,timezone
from hashlib import file_digest
import json
from math import ceil,exp,isfinite,log,sqrt
from pathlib import Path
import sqlite3
from statistics import mean,median
from tempfile import TemporaryDirectory

METHODS=('width','height','geometric','width_trend','height_trend','geometric_trend')
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE measurements(frame INTEGER,method TEXT,time_s REAL,box_px REAL,wheel_px REAL,
 stage TEXT,factor REAL,estimate_px REAL,relative_error_pct REAL,previous_frame INTEGER,
 lag_s REAL,box_growth_per_s REAL,wheel_growth_per_s REAL,growth_difference_per_s REAL,
 PRIMARY KEY(frame,method)) WITHOUT ROWID;
"""


def extract(db):
    if db.execute('SELECT count(DISTINCT clip) FROM field_frames').fetchone()[0]!=1:
        raise ValueError('need a single clip')
    for i,t,box,gear in db.execute("""SELECT r.frame,f.video_s,r.values_json,g.values_json
        FROM field_measurements r JOIN field_frames f USING(clip,frame)
        LEFT JOIN field_measurements g ON g.clip=r.clip AND g.frame=r.frame AND g.channel='gear'
        WHERE r.channel='recognition' ORDER BY r.frame"""):
        b=json.loads(box)
        wheel=None
        if gear:
            g=json.loads(gear)
            wheel=g['right']-g['left']
        w=b['right_px']-b['left_px']
        h=b['bottom_px']-b['top_px']
        yield i,t,w,h,wheel


def trend(times,lengths,end):
    """Predict the current log size using prior samples and the current sample only."""
    last=times[end]
    start=bisect_left(times,last-1.,0,end+1)
    if end-start<4 or any(times[i]-times[i-1]>.16 for i in range(start+1,end+1)):
        return lengths[end]
    x=[t-last for t in times[start:end+1]]
    y=[log(v) for v in lengths[start:end+1]]
    slope=median((y[j]-y[i])/(x[j]-x[i]) for j in range(len(x)) for i in range(j))
    return exp(median(b-slope*a for a,b in zip(x,y,strict=True)))


def measure(rows,method):
    """An initial scalar calibration. All subsequent comparisons use frozen factors."""
    if method not in METHODS or not rows:
        raise ValueError('missing sequence or unknown method')
    values=[]
    base=method.removesuffix('_trend')
    for i,t,w,h,g in rows:
        if (not all(isfinite(v) and v>0. for v in [w,h]+([] if g is None else [g]))
            or not isfinite(t) or values and (t<=values[-1][1] or i<=values[-1][0])):
            raise ValueError('invalid clock or dimensions')
        proxy={'width':w,'height':h,'geometric':sqrt(w*h)}[base]
        values.append((i,t,proxy,g))
    cutoff=values[0][1]+2.
    calibration=[g/p for _,t,p,g in values if t<cutoff and g is not None]
    if len(calibration)<5:
        raise ValueError('need at least five calibration pairs')
    factor=median(calibration)
    times=[r[1] for r in values]
    if method!=base:
        lengths=[r[2] for r in values]
        values=[(i,t,trend(times,lengths,j) if t>=cutoff else p,g)
                for j,(i,t,p,g) in enumerate(values)]
    for j,(i,t,p,g) in enumerate(values):
        stage='unpaired' if g is None else 'calibration' if t<cutoff else 'evaluation'
        gap=(None,)*5
        if stage=='evaluation':
            k=bisect_left(times,t-1.,0,j)
            options=[a for a in (k-1,k) if 0<=a<j]
            if options:
                a=min(options,key=lambda a:abs(t-times[a]-1.))
                previous,s,q,z=values[a]
                dt=t-s
                if z is not None and s>=cutoff and abs(dt-1.)<=.055:
                    rate=log(p/q)/dt
                    reference=log(g/z)/dt
                    gap=(previous,dt,rate,reference,rate-reference)
        predicted=p*factor if t>=cutoff else None
        error=100.*(predicted/g-1.) if stage=='evaluation' else None
        yield (i,method,t,p,g,stage,factor if t>=cutoff else None,predicted,error,*gap)


def summarize(rows):
    valid=[r for r in rows if r[5]=='evaluation']
    errors=[r[8] for r in valid]
    diff=[r[-1] for r in valid if r[-1] is not None]
    if not errors or not diff:
        raise ValueError('insufficient evaluation coverage')
    def p95(values):
        return sorted(map(abs,values))[ceil(len(values)*.95)-1]
    return dict(method=rows[0][1],frames=len(rows),unpaired=sum(r[5]=='unpaired' for r in rows),
                calibration=sum(r[5]=='calibration' for r in rows),evaluation=len(valid),
                bias_pct=round(mean(errors),4),median_abs_pct=round(median(map(abs,errors)),4),
                p95_abs_pct=round(p95(errors),4),over5_pct_count=sum(abs(x)>5. for x in errors),
                intervals=len(diff),median_abs_growth_per_s=round(median(map(abs,diff)),6),
                p95_abs_growth_per_s=round(p95(diff),6),
                opposite_sign=sum(r[-3]*r[-2]<0 for r in valid if r[-1] is not None))


def digest(path):
    with path.open('rb') as f:
        return file_digest(f,'sha256').hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('database',type=Path)
    p.add_argument('summary',type=Path)
    a=p.parse_args()
    if (a.database.exists() or a.summary.exists() or a.database.suffix!='.sqlite'
            or a.summary.suffix!='.csv'):
        p.error('choose new .sqlite and .csv filenames')
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        series=list(extract(db))
        channels=dict(db.execute("SELECT channel,input_sha256 FROM field_sources"))
    finally:
        db.close()
    metadata=dict(study='field_scale_v2',source=digest(a.source),channels=channels,
                  code=digest(Path(__file__)),calibration_s=2.,lag_tolerance_s=.055,trend_window_s=1.,
                  created_utc=datetime.now(timezone.utc).isoformat())
    results=[]
    with TemporaryDirectory(dir=a.database.parent) as tmp:
        path=Path(tmp)/'field.sqlite'
        out=sqlite3.connect(path)
        try:
            out.executescript('PRAGMA user_version=2;'+DDL)
            out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v)) for k,v in metadata.items()])
            for method in METHODS:
                data=list(measure(series,method))
                results.append(summarize(data))
                out.executemany('INSERT INTO measurements VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',data)
            out.commit()
        finally:
            out.close()
        if a.database.exists():
            raise FileExistsError(a.database)
        path.rename(a.database)
    with a.summary.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__=='__main__':
    main()
