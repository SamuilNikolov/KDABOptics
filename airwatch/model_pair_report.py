"""Aggregate paired optical, recognition, 1 Hz and measured CPU service outcomes."""
import argparse
from collections import Counter,defaultdict
import csv
import json
from pathlib import Path
import sqlite3

import numpy as np

from .analysis_store import validate
from .paired_store import audit

ARMS=('bundled','guarded')
OK=('inside','unresolved','ahead','behind')
LABELS=(*OK,'missing','unsupported','conflict')


def sides():
    return zip(ARMS,('baseline','candidate'))


def groups(rows,keys):
    grouped=defaultdict(list)
    for row in rows:
        grouped['all','all'].append(row)
        for k in keys:
            grouped[k,row[k]].append(row)
    return sorted(grouped.items())


def statistic(numbers,percentile=None):
    if not len(numbers):
        return None
    if not np.isfinite(numbers).all():
        raise ValueError('non-finite metric')
    value=np.mean(numbers) if percentile is None else np.percentile(numbers,percentile)
    return round(float(value),6)


def optics(rows):
    """Two denominators per profile and a fixed intersection for error comparisons."""
    out=dict(scheduled=len(rows),takes=len({r['pair_id'] for r in rows}),
             paths=len({r['trajectory'] for r in rows}))
    usable=lambda r,p:r[p]=='supported'
    matched=[r for r in rows if usable(r,'baseline') and usable(r,'candidate')]
    out['shared']=len(matched)
    for col,metric in [('_m','station'),('_height_m','height'),('_speed_mps','speed')]:
        for side,other in [('guarded','bundled'),('bundled','guarded')]:
            key=dict(sides())
            out[side+'_closer_'+metric]=sum(abs(r[key[side]+col])<abs(r[key[other]+col]) for r in matched)
    both_calls=[r for r in matched if r['baseline_type'] is not None and r['candidate_type'] is not None]
    out['shared_calls']=len(both_calls)
    transitions=Counter((r['baseline_type']==r['aircraft'],r['candidate_type']==r['aircraft'])
                        for r in both_calls)
    for k,tag in [((True,True),'both_correct'),((False,True),'improved'),
                  ((True,False),'lost'),((False,False),'both_wrong')]:
        out[tag]=transitions[k]
    for name,p in sides():
        arm=[r for r in rows if usable(r,p)]
        out[name+'_ok']=len(arm)
        for k in ('missing','unsupported'):
            out[name+'_'+k]=sum(r[p]==k for r in rows)
        for label,sub in [('own',arm),('shared',matched)]:
            key=name+'_'+label+'_'
            out[key+'voted']=sum(r[p+'_type'] is not None for r in sub)
            out[key+'correct']=sum(r[p+'_type']==r['aircraft'] for r in sub)
            out[key+'outside20']=sum(abs(r[p+'_m'])>20. for r in sub)
            for col,title in [('_m','station_m'),('_height_m','up_m'),('_speed_mps','forward_mps')]:
                x=[abs(r[p+col]) for r in sub]
                out[key+title+'_mae']=statistic(x)
                out[key+title+'_p95']=statistic(x,95)
    out['neither_position']=len(rows)-out['bundled_ok']-out['guarded_ok']+len(matched)
    return out


def state_rows(db):
    rows=list(db.execute('SELECT * FROM matched_states ORDER BY pair_id,tick'))
    for schedule,data in [('integer',[r for r in rows if 15<=r['tick']<=125 and r['tick']%10==5]),
                          ('grid',rows)]:
        for (group,value),sub in groups(data,['weather','aircraft']):
            yield dict(schedule=schedule,grouping=group,value=value,**optics(sub))


def confusion(db):
    rows=list(db.execute('SELECT * FROM matched_states WHERE tick BETWEEN 15 AND 125 AND tick%10=5'))
    families=sorted({r['aircraft'] for r in rows})
    for arm,p in sides():
        def key(r):
            if r[p]!='supported':
                return r[p]
            return r[p+'_type'] if r[p+'_type'] is not None else 'abstained'
        counts=Counter((r['aircraft'],key(r)) for r in rows)
        for target in families:
            for choice in sorted(set(families)|{k for _,k in counts}|{'missing','unsupported','abstained'}):
                yield dict(profile=arm,reference=target,prediction=choice,epochs=counts[target,choice])


def decision_counts(matrix,shift):
    """Count losses of support separately from changes on matched evidence."""
    if any(a not in LABELS or b not in LABELS or n<=0 for (a,b),n in matrix.items()):
        raise ValueError('unknown label or invalid count')
    target='inside' if shift==0 else 'ahead' if shift>0 else 'behind'
    out=dict(scheduled=sum(matrix.values()))
    for i,arm in enumerate(ARMS):
        for label in LABELS:
            out[arm+'_'+label]=sum(n for pair,n in matrix.items() if pair[i]==label)
        out[arm+'_ok']=sum(out[arm+'_'+k] for k in OK)
        out[arm+'_target']=out[arm+'_'+target]
    out['shared']=0
    counts=Counter()
    for (a,b),n in matrix.items():
        if a in OK and b in OK:
            out['shared']+=n
            counts[a==target,b==target]+=n
    out.update(both_target=counts[True,True],improved=counts[False,True],
               lost=counts[True,False],neither_target=counts[False,False])
    return out


def decision_rows(db):
    items=defaultdict(Counter)
    for r in db.execute("""
        SELECT weather,method,onset,shift_m,baseline,candidate,count(*) AS n
        FROM matched_decisions GROUP BY 1,2,3,4,5,6"""):
        for sky in ('all',r['weather']):
            k=sky,r['method'],r['onset'],r['shift_m']
            items[k][r['baseline'],r['candidate']]+=r['n']
    for (sky,method,onset,shift),matrix in sorted(items.items()):
        yield dict(weather=sky,method=method,onset=onset,shift_m=shift,**decision_counts(matrix,shift))


def costs(db):
    for arm in ARMS:
        rows=list(db.execute("""SELECT p.pair_id,p.run_order,t.weather,s.registered,s.service_s,s.fifo_delay_s
                                FROM source_pairs p JOIN takes t ON p.take_id=t.id
                                JOIN service s ON t.id=s.take_id WHERE p.profile=?
                                ORDER BY p.pair_id,s.slot""",(arm,)))
        for (group,value),sub in groups(rows,['weather','run_order']):
            work=np.array([r['service_s'] for r in sub])*1000.
            delay=np.array([r['fifo_delay_s'] for r in sub])*1000.
            yield dict(profile=arm,grouping=group,value=value,takes=len({r['pair_id'] for r in sub}),
                       frames=len(sub),rectified=sum(r['registered'] for r in sub),
                       service_hz=round(1000./float(work.mean()),3),
                       service_ms_p50=statistic(work,50),service_ms_p95=statistic(work,95),
                       service_max_ms=statistic(work,100),fifo_ms_p95=statistic(delay,95),
                       fifo_max_ms=statistic(delay,100),late100=int((delay>100.).sum()),
                       late_takes=len({r['pair_id'] for r in sub if r['fifo_delay_s']>.1}))


def export(db,prefix):
    files=[(prefix.with_name(prefix.name+'_'+tag+'.csv'),method) for tag,method in
           [('states',state_rows),('confusion',confusion),('decisions',decision_rows),('costs',costs)]]
    if any(p.exists() for p,_ in files):
        raise FileExistsError('need a new prefix')
    tables=[(p,list(method(db))) for p,method in files]
    for path,rows in tables:
        with path.open('x',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('database',type=Path)
    p.add_argument('prefix',type=Path)
    a=p.parse_args()
    db=sqlite3.connect(a.database.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        study=json.loads(db.execute("SELECT value FROM metadata WHERE key='study'").fetchone()[0])
        if study!='paired_models_v1':
            raise ValueError('different protocol')
        validate(db)
        n=db.execute('SELECT count(DISTINCT pair_id) FROM source_pairs').fetchone()[0]
        audit(db,n)
        db.row_factory=sqlite3.Row
        export(db,a.prefix)
        print('Verified and summarized paired sources',n)
    finally:
        db.close()


if __name__=='__main__':
    main()
