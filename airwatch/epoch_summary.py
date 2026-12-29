"""Summaries of support, clock disagreement and signed displacement from the local study."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .field_scale import digest

KEYS=('profile','pattern','quality','rule','population')


def describe(profile,pattern,quality,rule,population,mask,run,base):
    """Clock diagnostics use all selected histories, even when the rule withholds."""
    n,status,lo,hi,a,b=run[mask].T
    if not (np.array_equal(np.isfinite(a),status==0) and
            np.array_equal(np.isfinite(b),status==0) and not (a>b).any()):
        raise ValueError('mismatched decision')
    supported=status==0
    conflict=lo>hi+1.e-12
    center=(a+b)/2
    def mean(x):
        return round(float(np.mean(x[supported])),6) if supported.any() else None
    def count(x):
        return int(np.count_nonzero(x))
    behind=b<=-20
    ahead=a>=20
    inside=(a>-20)&(b<20)
    return dict(profile=profile,pattern=pattern,quality=quality,rule=rule,population=population,
        scheduled=14080,base=base,selected=count(mask),supported=count(supported),
        short=count(status==1),inconsistent=count(status==2),none=count(n==0),
        clock_conflict=count(conflict),positive_min=count(~conflict&(lo>0)),
        behind=count(behind),ahead=count(ahead),inside=count(inside),
        unresolved=count(supported&~(behind|ahead|inside)),
        **{k+str(shift):count(v) for shift in (15,25,40) for k,v in
           (('minus',b-shift<=-20),('plus',a+shift>=20))},
        **{k+str(shift):count(v) for shift in (25,40) for k,v in
           (('wrong_minus',a-shift>=20),('wrong_plus',b+shift<=-20))},
        bias_m=mean(center),mae_m=mean(abs(center)),width_m=mean(b-a))


def results(db,stop):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='epoch_witness_v1':
        raise ValueError('unexpected study')
    specs=meta['design']
    raw=np.asarray(db.execute("""SELECT id,draw,profile='guarded',both FROM histories JOIN takes USING(id)
                 WHERE shared=1 ORDER BY id,draw""").fetchall(),int)
    if len(raw)!=11654:
        raise ValueError('support changed')
    for pattern in specs['ages_ms']:
        for quality in specs['radius_s']:
            stop()
            arms={}
            for rule in specs['rules']:
                key=db.execute('SELECT run FROM runs WHERE pattern=? AND quality=? AND rule=?',
                               (pattern,quality,rule)).fetchone()[0]
                data=np.asarray(db.execute("""SELECT id,draw,count_tags,status,offset_min_s,offset_max_s,
                    low_m,high_m FROM results WHERE run=? ORDER BY id,draw""",(key,)).fetchall(),float)
                if not np.array_equal(data[:,:2],raw[:,:2]):
                    raise ValueError('missing arm')
                arms[rule]=data[:,2:]
            common=np.logical_and.reduce([r[:,1]==0 for r in arms.values()])
            for profile in ('guarded','bundled'):
                selected=raw[:,2]==int(profile=='guarded')
                for pop,keep in [('all',selected),('common',selected&common),('both',selected&(raw[:,3]==1))]:
                    for name,run in arms.items():
                        yield describe(profile,pattern,quality,name,pop,keep,run,int(selected.sum()))


def export(a,study,size):
    def stop():
        if any((d/'STOP').exists() for d in [a.source.parent,*a.stop_dir]):
            raise InterruptedError('stop requested')
    if a.output.suffix!='.csv' or a.output.exists():
        raise ValueError('new CSV required')
    stop()
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        rows=list(study(db,stop))
    finally:
        db.close()
    if len(rows)!=size:
        raise ValueError('missing estimates')
    with a.output.with_suffix('.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
            created=datetime.now(timezone.utc).isoformat()),f)
    with a.output.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Summarized',len(rows),'matched groups')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source','output'):
        p.add_argument(key,type=Path)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    export(p.parse_args(),results,1008)


if __name__=='__main__':
    main()
