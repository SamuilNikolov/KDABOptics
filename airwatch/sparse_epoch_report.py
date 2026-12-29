"""Paired changes in threshold decisions under lost and incorrect timestamps."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .field_scale import digest
from .receipt_report import report


def compare(rows,reference):
    if not rows or rows.keys()!=reference.keys():
        raise ValueError('unmatched comparison')
    keys=sorted(rows)
    a=np.array([rows[k] for k in keys])
    b=np.array([reference[k] for k in keys])
    if not np.array_equal(a[:,2:],b[:,2:]):
        raise ValueError('different eligibility')
    results=report(a)
    def tests(x):
        lo,hi=x[:,:2].T
        null=(lo>=20.)|(hi<=-20.)
        minus=(hi-25<=-20.)&(hi>-20.)
        plus=(lo+25>=20.)&(lo<20.)
        return dict(false=null,new_minus25=minus,new_plus25=plus)
    left,right=tests(a),tests(b)
    for k,x in left.items():
        results['added_'+k]=int((x&~right[k]).sum())
        results['lost_'+k]=int((~x&right[k]).sum())
    return results


def collect(db):
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='sparse_epochs_v1':
        raise ValueError('different input')
    rows=[]
    for pattern,fault in db.execute('SELECT DISTINCT pattern,fault FROM arms ORDER BY pattern,fault'):
        methods={}
        for arm,name in db.execute('SELECT arm,method FROM arms WHERE pattern=? AND fault=? ORDER BY arm',
                                  (pattern,fault)):
            methods[name]={(i,d):(a,b,n,t) for i,d,a,b,n,t in db.execute(
               """SELECT id,draw,low_m,high_m,tags,late FROM intervals JOIN support USING(id,draw)
               WHERE arm=? AND reason='ready' ORDER BY id,draw""",(arm,))}
        if len(methods)!=6 or len(methods['prefer3'])!=2832:
            raise ValueError('different set of histories')
        for group in ('all','none','one','two','three_plus'):
            def pick(values):
                return {k:v for k,v in values.items() if group=='all' or
                        ('none','one','two','three_plus')[min(v[2],3)]==group}
            ref=pick(methods['prefer3'])
            if not ref:
                continue
            for m,data in methods.items():
                rows.append(dict(pattern=pattern,fault=fault,tag_count=group,method=m,
                                 **compare(pick(data),ref)))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('fresh output required')
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=collect(db)
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                  csv=digest(a.csv),code=digest(Path(__file__)),
                  metrics=digest(Path(__file__).with_name('receipt_report.py'))),f)


if __name__=='__main__':
    main()
