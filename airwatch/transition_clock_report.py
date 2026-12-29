"""Compare decisions against the final scheduled opportunity, including abstentions."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np

from .field_scale import digest
from .transition_clock import METHODS,metrics
from .transition_study import read


def collect(db):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if (meta['study']!='transition_study_v1' or meta['protocol']['methods']!=list(METHODS)
            or meta['hashes']['transition_clock']!=digest(Path(__file__).with_name('transition_clock.py'))):
        raise ValueError('wrong evaluation protocol')
    keys=list(db.execute("SELECT id,draw FROM histories WHERE reason='ready' ORDER BY id,draw"))
    names=','.join(METHODS)
    if len(keys)!=2832:
        raise ValueError('eligibility changed')
    for clock,fault in db.execute("SELECT clock,fault FROM clocks ORDER BY clock"):
        for test,event,m,span,truth in db.execute(
                'SELECT test,event,shift_m,span,truth FROM tests ORDER BY test'):
            rows=list(db.execute(f"""SELECT id,draw,{names} FROM calls
                      WHERE clock=? AND test=? ORDER BY id,draw""",(clock,test)))
            if [r[:2] for r in rows]!=keys:
                raise ValueError('unmatched outcomes')
            a=np.asarray(rows)[:,2:]
            for r in metrics(a,truth):
                yield dict(fault=fault,event=event,shift_m=m,opportunities=span,target=truth,**r)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    with read(a.source) as db:
        rows=list(collect(db))
    if len(rows)!=1332:
        raise ValueError('incomplete schedule')
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                   csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
