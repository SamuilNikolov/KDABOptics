"""Registered first, sustained and censored outcomes from continuous report histories."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3

import numpy as np

from .anchor_comparison import write
from .field_scale import digest
from .rolling_evidence import (CHANGE,CLOCKS,HORIZON,N,PRE,RULES,decode,plans,score)


def latency(indices,elapsed):
    """Time is relative to receipt of the first changed report, including its budget."""
    use=indices>=0
    sample=elapsed[np.flatnonzero(use),indices[use]]
    if not len(sample):
        return None
    return round(float(np.median(sample)),5)


def results(x,stable,elapsed,event,shift,ref):
    response=score(x,event,shift)
    first=response.first
    sustained=response.sustained
    def n(mask):
        return int(np.count_nonzero(mask))
    hit=first>=0
    repeat=sustained>=0
    prior=ref.sustained>=0
    pre=response.pre_ok
    risk=pre&ref.pre_ok
    out=dict(trials=len(x),pre_correct=n(pre),pre_wrong=n(response.pre_wrong),
             pre_unknown=n(~pre&~response.pre_wrong),opportunities=len(x)*HORIZON,
             missing=int(response.missing.sum()),unresolved=int(response.unresolved.sum()),
             wrong=int(response.wrong.sum()),any_wrong=n(response.wrong>0),
             first=n(hit),sustained=n(repeat),censored=n(~repeat),
             no_decision=n(response.unresolved+response.missing==HORIZON),
             first_median_s=latency(first,elapsed),sustained_median_s=latency(sustained,elapsed),
             reverted=n(response.reverted),observed_start_sustained=n(pre&repeat),
             shared_pre=n(risk),shared_sustained=n(risk&repeat),shared_ref=n(risk&prior),
             added_vs_window=n(repeat&~prior),lost_vs_window=n(prior&~repeat))
    truth=np.sign(shift) if event=='onset' else 0
    wrong=(x[:,PRE:]<=1)&(x[:,PRE:]!=truth)
    out['wrong_first']=n(wrong[:,0])
    out['wrong_repeat']=n((wrong[:,1:]&wrong[:,:-1]&(x[:,PRE+1:]==x[:,PRE:-1])).any(1))
    if event=='onset':
        same=stable[:,PRE:]==truth
        out['sustained_without_control_call']=n(repeat&~same.any(1))
    else:
        out['sustained_without_control_call']=None
    for j in range(HORIZON):
        out['first_by_'+str(j+1)]=n(hit&(first<=j))
        out['sustained_by_'+str(j+1)]=n(repeat&(sustained<=j))
    return out


def collect(db):
    meta={k:json.loads(v) for k,v in db.execute('SELECT * FROM meta')}
    if (meta['study']!='rolling_study_v1' or meta['settings']['rules']!=list(RULES)
            or meta['hashes']['rolling_evidence']!=digest(Path(__file__).with_name('rolling_evidence.py'))):
        raise ValueError('different timeline or implementation')
    keys=list(db.execute('SELECT id,draw FROM histories ORDER BY id,draw'))
    times=list(db.execute('SELECT id,draw,j,receipt_s FROM packets ORDER BY id,draw,j'))
    if len(keys)!=3840 or [r[:3] for r in times]!=[(*k,j) for k in keys for j in range(N)]:
        raise ValueError('incomplete time history')
    t=np.asarray([r[3] for r in times]).reshape(len(keys),N)
    elapsed=t[:,CHANGE:]-t[:,CHANGE,None]+meta['settings']['wait_ms']/1000.
    groups=list(db.execute('SELECT id,config,sky FROM takes ORDER BY id'))
    fields={'all':np.ones(len(keys),bool)}
    for j in (1,2):
        for v in sorted({r[j] for r in groups}):
            ids={r[0] for r in groups if r[j]==v}
            fields[v]=np.array([i in ids for i,_ in keys])
    for clock in CLOCKS:
        for event,shift in plans():
            test=db.execute('SELECT test FROM tests WHERE clock=? AND event=? AND shift_m=?',
                            (clock,event,shift)).fetchone()[0]
            rows=list(db.execute('SELECT * FROM actions WHERE test=? ORDER BY id,draw',(test,)))
            if [r[1:3] for r in rows]!=keys:
                raise ValueError('unpaired controls')
            states=[decode([r[3+j] for r in rows]) for j in range(len(RULES))]
            if event=='stable':
                stable=states
            elif event=='onset' and any(not np.array_equal(x[:,:PRE],z[:,:PRE])
                                          for x,z in zip(states,stable,strict=True)):
                raise ValueError('future changes affected earlier calls')
            for label,mask in fields.items():
                if label!='all' and (clock!='sparse' or abs(shift)>25):
                    continue
                ref=score(states[0][mask],event,shift)
                for m,x,z in zip(RULES,states,stable,strict=True):
                    yield dict(clock=clock,event=event,shift_m=shift,subset=label,method=m,
                               **results(x[mask],z[mask],elapsed[mask],event,shift,ref))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('csv',type=Path)
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new output required')
    with closing(sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=list(collect(db))
    if len(rows)!=564:
        raise ValueError('unexpected results')
    write(a.csv,rows)
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.source),
                  csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
