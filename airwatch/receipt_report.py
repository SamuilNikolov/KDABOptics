"""Reconcile receiver-time budgets, including controls already outside the decision band."""
import argparse
from contextlib import closing
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .field_scale import digest
from .receipt_clock import BUDGETS,CLOCKS,PROFILES
from .receipt_study import METHODS,QUEUES


def avg(values):
    return round(float(np.mean(values)),6) if len(values) else None


def report(values):
    a=np.asarray(values,float).reshape(-1,4)
    lo,hi,n,used=a.T
    if not np.isfinite(a).all() or np.any((lo>hi)|(used<3)|(used>5)|(n<0)|(n>used)):
        raise ValueError('bad scored history')
    negative=hi<=-20.
    positive=lo>=20.
    inside=(lo>-20.)&(hi<20.)
    def count(v):
        return int(np.count_nonzero(v))
    out=dict(eligible=len(lo),tags3=count(n>=3),behind=count(negative),ahead=count(positive),
             inside=count(inside),unresolved=count(~(negative|positive|inside)),
             bias_m=avg((lo+hi)/2.),mae_m=avg(np.abs((lo+hi)/2.)),width_m=avg(hi-lo))
    for k in (15,25,40):
        for name,flag,already in [('minus',hi-k<=-20.,negative),('plus',lo+k>=20.,positive)]:
            key=name+str(k)
            out[key]=count(flag)
            if k>=25:
                out['new_'+key]=count(flag&~already)
                out['from_inside_'+key]=count(flag&inside)
    return out


def receive(db):
    records=[]
    for queue in QUEUES:
        for budget in BUDGETS:
            for method in METHODS:
                args=(queue,budget,method)
                stream=db.execute("""SELECT status,relative_s,completion_s-receipt_s,kept
                      FROM observations WHERE queue=? AND budget=? AND method=?""",args)
                counts={k:0 for k in ('lost','no_recent_frame','no_fit','slow','used')}
                age=[]
                completed=[]
                for status,relative,lag,kept in stream:
                    counts[status]+=1
                    if (kept==0)!=(status=='lost'):
                        raise ValueError('loss changed')
                    if lag is not None and (lag>BUDGETS[budget]+1e-8 or not -.200001<=relative<=1e-8):
                        raise ValueError('join outside budget')
                    if status=='used':
                        age.append(-1000*relative)
                        completed.append(lag*1000)
                if sum(counts.values())!=38400:
                    raise ValueError('incomplete packets')
                failures={r[0]:r[1] for r in db.execute("""SELECT reason,count(*) FROM histories
                    JOIN variants USING(variant) JOIN paths USING(path)
                    WHERE queue=? AND budget=? AND method=? GROUP BY reason""",args)}
                if sum(failures.values())!=3840:
                    raise ValueError('incomplete histories')
                records.append(dict(queue=queue,budget=budget,method=method,packets=38400,
                        **counts,mean_recorded_age_ms=avg(age),
                        finished_after_receipt=sum(t>0 for t in completed),
                        max_completion_lag_ms=round(max(completed),6),scheduled=3840,
                        **{k:failures.get(k,0) for k in ('early_short','late_short','both_short','ready')}))
    return records


def collect(db):
    db.row_factory=sqlite3.Row
    if json.loads(db.execute("SELECT value FROM meta WHERE key='study'").fetchone()[0])!='receipt_study_v1':
        raise ValueError('unexpected source')
    shared={(i,d) for i,d,n in db.execute("""SELECT id,draw,count(*) FROM histories JOIN variants USING(variant)
                 JOIN paths USING(path) WHERE reason='ready' GROUP BY id,draw""") if n==12}
    arms=list(db.execute('SELECT * FROM arms ORDER BY arm'))
    if {(p,c) for _,p,c in arms}!={(p,c) for p in PROFILES for c in CLOCKS}:
        raise ValueError('unexpected timestamp settings')
    summary=[]
    grouped=[]
    for queue in QUEUES:
        for budget in BUDGETS:
            for method in METHODS:
                sources=list(db.execute("""SELECT variant,id,sky,config FROM variants JOIN paths USING(path)
                       JOIN takes USING(id) WHERE queue=? AND budget=? AND method=? ORDER BY id""",
                       (queue,budget,method)))
                if len(sources)!=15:
                    raise ValueError('incomplete design')
                for arm,profile,clock in arms:
                    common=[]
                    ready=[]
                    strata={}
                    for variant,i,sky,config in sources:
                        stream=db.execute('''SELECT draw,low_m,high_m,tagged,used,reason FROM calls
                              JOIN histories USING(variant,draw) WHERE variant=? AND arm=? ORDER BY draw''',
                              (variant,arm))
                        for k,row in zip(range(256),stream,strict=True):
                            d,lo,hi,tag,n,reason=row
                            if d!=k or (lo is None)!=(hi is None) or (lo is None)!=(reason!='ready'):
                                raise ValueError('missing result or changed eligibility')
                            if lo is None:
                                continue
                            values=(lo,hi,tag,n)
                            ready.append(values)
                            if (i,d) in shared:
                                common.append(values)
                            if queue=='one' and budget=='wait50':
                                for label in [('sky',sky),('passage',config)]:
                                    strata.setdefault(label,[]).append(values)
                    if len(common)!=len(shared):
                        raise ValueError('incomplete paired subset')
                    spec=dict(queue=queue,budget=budget,method=method,pattern=profile,clock=clock)
                    for name,values in [('available',ready),('shared',common)]:
                        summary.append(dict(spec,sample=name,scheduled=3840,**report(values)))
                    for (field,label),values in sorted(strata.items()):
                        grouped.append(dict(spec,group=field,condition=label,
                                        scheduled=1280 if field=='sky' else 768,**report(values)))
    return dict(receipt_coverage=receive(db),receipt_decisions=summary,receipt_groups=grouped)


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
        json.dump(dict(version=1,created=datetime.now(timezone.utc).isoformat(),
                       source=digest(a.source),code=digest(Path(__file__)),artifacts=hashes),f)
    print('Summarized',sum(map(len,tables.values())),'conditions')


if __name__=='__main__':
    main()
