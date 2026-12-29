"""Aggregate the matched delayed-report replay, preserving unsupported histories."""
from collections import Counter,defaultdict
import argparse
from datetime import datetime,timezone
from itertools import groupby
import json
from pathlib import Path
import sqlite3

from .anchor_comparison import write
from .field_scale import digest

COLUMNS=('behind','ahead','inside','unresolved','minus15','plus15','minus25','plus25',
         'minus40','plus40','wrong_minus25','wrong_plus25','wrong_minus40','wrong_plus40')


def metrics(a,b):
    if a is None or b is None or a>b:
        raise ValueError('invalid supported interval')
    behind=b<=-20
    ahead=a>=20
    inside=a>-20 and b<20
    center=(a+b)*.5
    return dict(behind=int(behind),ahead=int(ahead),inside=int(inside),
        unresolved=int(not (ahead or behind or inside)),bias_m=center,mae_m=abs(center),width_m=b-a,
        **{k+str(s):int(v) for s in (15,25,40) for k,v in (('minus',b-s<=-20),('plus',a+s>=20))},
        **{k+str(s):int(v) for s in (25,40) for k,v in (('wrong_minus',a-s>=20),('wrong_plus',b+s<=-20))})


def summarize(db,stop):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='freshness_anchor_v1':
        raise ValueError('wrong study')
    totals=defaultdict(Counter)
    cells={}
    for idx,profile in db.execute('SELECT id,profile FROM takes ORDER BY id'):
        stop()
        masks=list(db.execute('SELECT draw,shared,both FROM support WHERE id=? ORDER BY draw',(idx,)))
        if [r[0] for r in masks]!=list(range(256)) or any(b>a for _,a,b in masks):
            raise ValueError('bad support')
        data=db.execute('''SELECT method,extra_ms,clock,draw,low_m,high_m FROM windows
            WHERE id=? ORDER BY method,extra_ms,clock,draw''',(idx,))
        n=0
        for key,rows in groupby(data,key=lambda r:r[:3]):
            n+=1
            within=totals['within',profile,*key]
            across=totals['across',profile,*key]
            for (j,available,both),r in zip(masks,rows,strict=True):
                if r[3]!=j:
                    raise ValueError('unmatched draw')
                if available:
                    score=metrics(*r[4:])
                    within.update(score)
                    if both:
                        across.update(score)
        if n!=120:
            raise ValueError('missing arm')
        cells[idx]=(profile,sum(x[1] for x in masks),sum(x[2] for x in masks))
    for (scope,profile,method,ms,clock),counts in sorted(totals.items()):
        values=[r[1 if scope=='within' else 2] for r in cells.values() if r[0]==profile]
        usable=sum(values)
        if len(values)!=55 or sum(counts[k] for k in COLUMNS[:4])!=usable or not usable:
            raise ValueError('bad counts')
        yield dict(scope=scope,profile=profile,method=method,extra_ms=ms,clock=clock,
            scheduled=256*len(values),usable=usable,recordings=sum(n>0 for n in values),
            **{k:counts[k] for k in COLUMNS},
            **{k:round(counts[k]/usable,6) for k in ('bias_m','mae_m','width_m')})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('summary',type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    a=p.parse_args()
    def stop():
        if any((d/'STOP').exists() for d in [a.source.parent,*a.stop_dir]):
            raise InterruptedError('stop requested')
    if a.summary.suffix!='.csv' or a.summary.exists():
        p.error('fresh CSV required')
    stop()
    db=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        out=list(summarize(db,stop))
    finally:
        db.close()
    if len(out)!=480:
        raise ValueError('bad row count')
    with a.summary.with_suffix('.local.json').open('x') as f:
        json.dump(dict(version=1,source=digest(a.source),code=digest(Path(__file__)),
                       created=datetime.now(timezone.utc).isoformat()),f)
    write(a.summary,out)
    print('Checked and summarized',len(out),'comparisons')


if __name__=='__main__':
    main()
