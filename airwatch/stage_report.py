"""Reconcile the bounded stereo pipeline and compare residual error tails."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

from .field_scale import digest
from .projective_budget import changes,queries,timings
from .refresh_summary import SKIES,quantile
from .stereo_stages import QUEUES,RULES


def verify(rows,queue):
    """Check resource order, processing costs and work limits independently."""
    count,split,extra=QUEUES[queue]
    left=prep=right=join=0.
    ids=[]
    prev=-1
    for r in rows:
        begin=r['admitted']
        first=r['first_done']
        second=r['second_done']
        stage=r['prep_done']
        meet=r['join_start']
        finish=r['finish_s']
        stamp=r['slot']/30.
        if r['slot']<=prev:
            raise ValueError('duplicate or out-of-order exposure')
        prev=r['slot']
        actual=(begin,first-r['first_s'],stage-r['prep_s'],second-r['second_s']+r['prep_s'],
                meet,finish-r['group_s']-extra)
        minimum=(max(stamp,ids[-count] if len(ids)>=count else 0.),max(begin,left),
                 max(begin,prep if split else right),max(stage,right),max(first,second,join),meet)
        if not all(abs(a-b)<1.e-9 for a,b in zip(actual,minimum,strict=True)):
            raise ValueError('schedule violates capacity, order or costs')
        ids.append(finish)
        left,prep,right,join=first,stage,second,finish


def matched(db,table,key,queue):
    result={k:{} for k in RULES}
    for row in db.execute('SELECT * FROM '+table+' WHERE queue=? ORDER BY id,policy,'+key,(queue,)):
        result[row['policy']][row['sha'],row[key]]=row
    n=131 if key=='tick' else 256
    if any(len(rows)!=n*15 for rows in result.values()):
        raise ValueError('unmatched histories')
    return result


def tails(rows,ref):
    out=queries(rows,ref)
    def far(r):
        return r['along_m'] is not None and abs(r['along_m'])>=20
    errors=[abs(r['along_m']) for r in rows.values() if r['along_m'] is not None]
    out.update(failed_fit=sum(r['status']=='failed_fit' for r in rows.values()),
               short_run=sum(r['status']=='short_run' for r in rows.values()),
               worst_m=quantile(errors,1.),far=sum(map(far,rows.values())),
               far_added=sum(far(r) and ref[k]['along_m'] is None for k,r in rows.items()),
               far_crossed=sum(far(r) and ref[k]['along_m'] is not None and not far(ref[k])
                               for k,r in rows.items()),
               far_no_longer=sum(far(ref[k]) and not far(r) for k,r in rows.items()))
    if sum(out[k] for k in ('positions','failed_fit','short_run','late','no_fix',
                           'unprocessed','unsupported'))!=len(rows):
        raise ValueError('unaccounted query')
    return out


def collect(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='stereo_stages_v1':
        raise ValueError('unexpected study')
    costs=[]
    summary=[]
    for queue,(capacity,split,extra) in QUEUES.items():
        rows=[]
        keys=[r[0] for r in db.execute('SELECT id FROM schedules WHERE queue=? ORDER BY id',(queue,))]
        if len(keys)!=15:
            raise ValueError('incomplete grid')
        for key in keys:
            trace=list(db.execute('SELECT * FROM pipeline WHERE id=? ORDER BY slot',(key,)))
            verify(trace,queue)
            rows.extend(trace)
        delay=[1000*(r['admitted']-r['slot']/30.) for r in rows]
        costs.append(dict(queue=queue,capacity=capacity,split=int(split),extra_ms=extra*1000,
                      p95_admission_ms=quantile(delay,.95),**timings(rows)))
        pos=matched(db,'positions','tick',queue)
        outcomes=matched(db,'evidence','draw',queue)
        for sky in ('all',*SKIES):
            def subset(data):
                return {k:r for k,r in data.items() if sky=='all' or r['sky']==sky}
            refq=subset(pos['offline'])
            refd=subset(outcomes['offline'])
            for rule in RULES:
                metrics=tails(subset(pos[rule]),refq)
                radio=changes(subset(outcomes[rule]),refd)
                summary.append(dict(queue=queue,sky=sky,rule=rule,**metrics,**radio))
    return {'stage_costs':costs,'stage_recovery':summary}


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
        info={k:digest(Path(__file__).with_name(k+'.py')) for k in
              ('stage_report','stereo_stages','projective_budget','refresh_summary')}
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),artifacts=hashes,
                       source=digest(a.source),code=info),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
