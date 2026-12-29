"""Summarize displacement calls separately from coverage of the timing calculation."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .field_scale import digest


def aggregate(rows):
    tags,splits,status,a,b,ideal=rows.T
    valid=status==0
    n=int(valid.sum())
    if (not all(np.array_equal(np.isfinite(v),valid) for v in (a,b,ideal)) or np.any(a>b)):
        raise ValueError('bad output')
    def count(x):
        return int(x.sum())
    def mean(x):
        return round(float(np.mean(x[valid])),6) if n else None
    center=(a+b)/2
    behind=b<=-20
    ahead=a>=20
    inside=(a>-20)&(b<20)
    return dict(scheduled=14080,base=len(rows),tagged_three=count(tags>=3),no_split=count(splits==0),
        supported=n,short=count(status==1),conflict=count(status==2),
        timing_miss=count((a>ideal+1.e-6)|(b<ideal-1.e-6)),behind=count(behind),ahead=count(ahead),
        inside=count(inside),unresolved=count(valid&~(behind|ahead|inside)),
        **{k+str(s):count(v) for s in (15,25,40) for k,v in (('minus',b-s<=-20),('plus',a+s>=20))},
        **{k+str(s):count(v) for s in (25,40) for k,v in (('wrong_minus',a-s>=20),('wrong_plus',b+s<=-20))},
        bias_m=mean(center),mae_m=mean(abs(center)),width_m=mean(b-a),
        timing_mae_m=mean(abs(ideal-center)))


def results(db):
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='age_break_v1':
        raise ValueError('wrong study')
    ids=np.asarray(db.execute("""SELECT id,draw,profile='guarded',both FROM matched
                               ORDER BY id,draw""").fetchall(),int)
    for i,pat,quality,rule in db.execute('SELECT * FROM tests ORDER BY test'):
        data=np.asarray(db.execute("""SELECT id,draw,tags,splits,status,low_m,high_m,exact_time_m
                   FROM decisions WHERE test=? ORDER BY id,draw""",(i,)).fetchall(),float)
        if not np.array_equal(data[:,:2],ids[:,:2]):
            raise ValueError('missing schedules')
        for p in ('guarded','bundled'):
            keep=ids[:,2]==int(p=='guarded')
            for pop,mask in [('all',keep),('both',keep&(ids[:,3]==1))]:
                yield dict(profile=p,pattern=pat,quality=quality,rule=rule,population=pop,
                           **aggregate(data[mask,2:]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    if a.output.suffix!='.csv' or a.output.exists():
        p.error('fresh CSV required')
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=[]
        for row in results(db):
            if any((x/'STOP').exists() for x in [a.source.parent,*a.stop_dir]):
                raise InterruptedError('stop requested')
            rows.append(row)
    finally:
        db.close()
    if len(rows)!=840:
        raise ValueError('incomplete comparison')
    with a.output.with_suffix('.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
                created=datetime.now(timezone.utc).isoformat()),f)
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Scored',len(rows),'groups')


if __name__=='__main__':
    main()
