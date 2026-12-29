"""Matched deadline effects, including missed and newly introduced decisions."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest
from .projective_delivery import ARMS,QUEUES,POLICIES
from .refresh_summary import average,quantile,radio,SKIES


def timings(rows):
    if len(rows)!=7169:
        raise ValueError('missing execution times')
    delay=[1000*(r['finish_s']-r['slot']/30.) for r in rows]
    service=[1000*r['service_s'] for r in rows]
    return dict(planned=7200,processed=len(delay),p50_service_ms=quantile(service,.5),
                p95_service_ms=quantile(service,.95),p95_age_ms=quantile(delay,.95),
                worst_age_ms=quantile(delay,1.),late33=sum(x>1000/30 for x in delay),
                late50=sum(x>50 for x in delay),late100=sum(x>100 for x in delay))


def queries(rows,ref):
    if rows.keys()!=ref.keys():
        raise ValueError('unpaired queries')
    def ok(r):
        return r['status']=='supported'
    valid=[k for k in rows if ok(rows[k])]
    paired=[k for k in valid if ok(ref[k])]
    out=dict(ticks=len(rows),positions=len(valid),shared_ticks=len(paired),
             projected=sum(rows[k]['age_s']>0 for k in valid),
             lost_ticks=sum(ok(ref[k]) and not ok(rows[k]) for k in rows),
             new_ticks=len(valid)-len(paired))
    for status in ('unsupported','unprocessed','late','no_fix'):
        out[status]=sum(r['status']==status for r in rows.values())
    for field in ('along_m','vertical_m','speed_mps'):
        err=[abs(rows[k][field]) for k in valid]
        out['all_'+field]=average(err)
        out['p95_'+field]=quantile(err,.95)
        out['shared_'+field]=average([abs(rows[k][field]) for k in paired])
        out['offline_'+field]=average([abs(ref[k][field]) for k in paired])
    return out


def changes(data,ref):
    out=radio({},data,ref)
    def direction(r):
        return (r['low_m'] is not None and r['high_m']-25<=-20,
                r['low_m'] is not None and r['low_m']+25>=20,
                r['control'] in ('ahead','behind'))
    diffs=[(direction(data[k]),direction(ref[k])) for k in data]
    for j,field in enumerate(('minus25','plus25','false')):
        out['added_'+field]=sum(a[j] and not b[j] for a,b in diffs)
        out['lost_'+field]=sum(b[j] and not a[j] for a,b in diffs)
    return out


def subsets(db,view,key,mode,queue):
    rows={p:{} for p in POLICIES}
    for r in db.execute('SELECT * FROM '+view+' WHERE mode=? AND queue=? ORDER BY id,policy,'+key,
                         (mode,queue)):
        rows[r['policy']][r['sha'],r[key]]=r
    n=15*(131 if view=='positions' else 256)
    if any(len(x)!=n for x in rows.values()):
        raise ValueError('incomplete schedule')
    return rows


def collect(db):
    db.row_factory=sqlite3.Row
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if meta['study']!='projective_delivery_v1':
        raise ValueError('different study')
    out={'stereo_service':[],'stereo_budget':[]}
    for mode in ARMS:
        for queue in QUEUES:
            info=dict(mode=mode,queue=queue)
            costs=list(db.execute('SELECT * FROM timing WHERE mode=? AND queue=?',(mode,queue)))
            out['stereo_service'].append(dict(info,**timings(costs)))
            pos=subsets(db,'positions','tick',mode,queue)
            draws=subsets(db,'evidence','draw',mode,queue)
            for sky in ['all',*SKIES] if mode=='similarity_guard' else ['all']:
                def subset(data):
                    return {k:r for k,r in data.items() if sky=='all' or r['sky']==sky}
                refq=subset(pos['offline'])
                refd=subset(draws['offline'])
                for p in POLICIES:
                    state=queries(subset(pos[p]),refq)
                    result=changes(subset(draws[p]),refd)
                    out['stereo_budget'].append(dict(info,sky=sky,policy=p,**state,**result))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        tables=collect(db)
    a.output.mkdir()
    hashes={}
    for name,rows in tables.items():
        path=a.output/(name+'.csv')
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
        hashes[name]=digest(path)
    with (a.output/'summary.local.json').open('x') as f:
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),artifacts=hashes,
                       source=digest(a.source),code=digest(Path(__file__)),
                       metrics=digest(Path(__file__).with_name('refresh_summary.py'))),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
