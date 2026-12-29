"""Compare all six frozen corrections on common histories, separately by sky and passage."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .anchor_comparison import aligned,optical,radio
from .bounded_anchor import RULES
from .field_scale import digest
from .refresh_summary import quantile


def collect(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='rotating_anchor_v1':
        raise ValueError('unexpected study')
    yes=aligned(db,'epochs','tick','guarded',RULES)
    eligible=aligned(db,'draws','draw','guarded',RULES)
    strata=[('all','all')]
    for k in ('config','sky'):
        strata.extend((k,r[0]) for r in db.execute(f'SELECT DISTINCT {k} FROM takes ORDER BY 1'))
    for method in RULES:
        pos=list(db.execute('SELECT * FROM optical WHERE method=? ORDER BY id,tick',(method,)))
        calls=list(db.execute('''SELECT * FROM radio JOIN decisions USING(id,method,draw)
                         WHERE method=? ORDER BY id,draw''',(method,)))
        if len(pos)!=1965 or len(calls)!=3840:
            raise ValueError('incomplete schedule')
        for field,value in strata:
            states=[r for r in pos if field=='all' or r[field]==value]
            histories=[r for r in calls if field=='all' or r[field]==value]
            points=[r for r in states if (r['id'],r['tick']) in yes]
            shared=[r for r in histories if (r['id'],r['draw']) in eligible]
            yield dict(method=method,group=field,condition=value,
                recordings=len({r['id'] for r in states}),ticks=len(states),
                supported=sum(r['status']=='supported' for r in states),
                unsupported=sum(r['status']=='unsupported' for r in states),
                shared_ticks=len(points),far=sum(abs(r['along_m'])>=20 for r in points),
                p95_along_m=quantile([abs(r['along_m']) for r in points],.95),
                **optical(points),scheduled=len(histories),
                usable=sum(r['low_m'] is not None for r in histories),
                outside_support=sum(r['support_code']=='unsupported' for r in histories),
                shared=len(shared),**radio(shared))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if proof.exists() or a.csv.exists():
        p.error('choose a fresh output')
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(collect(db))
    with a.csv.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),study=digest(a.source),
               report=digest(a.csv),code=digest(Path(__file__)),
               metrics=digest(Path(__file__).with_name('anchor_comparison.py'))),f)


if __name__=='__main__':
    main()
