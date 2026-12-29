"""Recompute causal tracks under service-time admission on the original real clips."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from .anchor_comparison import write
from .distinct_study import read
from .field_scale import digest
from .frozen_pairs import create
from .peak_cadence import POLICIES,dispatch
from .peak_track import MODES,follow
from .peak_worker_report import PERIOD_MS,check
from .rear_match import Proposal
from .refresh_summary import quantile

DDL="""
CREATE TABLE events(source TEXT,block INTEGER,workers INTEGER,policy TEXT,frame INTEGER,
 release_ms REAL,cost_ms REAL,start_ms REAL,finish_ms REAL,delivery TEXT,
 PRIMARY KEY(source,block,workers,policy,frame)) WITHOUT ROWID;
CREATE TABLE decisions(source TEXT,block INTEGER,workers INTEGER,policy TEXT,frame INTEGER,
 mode TEXT,rank INTEGER,reason TEXT,result TEXT,
 PRIMARY KEY(source,block,workers,policy,frame,mode),
 FOREIGN KEY(source,block,workers,policy,frame) REFERENCES events) WITHOUT ROWID;
"""


def sequence(db,workers,source,b,w,period,known,base,policy):
    key=source,b,w
    rows=list(workers.execute('''SELECT frame,t_s,search_ms FROM frames WHERE source=?
                               AND block=? AND workers=? ORDER BY frame''',key))
    exceptions={(i,r):Proposal(x,y,u,v,s,u-x) for i,r,x,y,u,v,s in workers.execute(
        'SELECT frame,rank,x1,y1,x2,y2,score FROM changes WHERE source=? AND block=? AND workers=?',key)}
    expected={(i,m):(r,reason) for i,m,r,reason in workers.execute(
        'SELECT frame,mode,rank,reason FROM choices WHERE source=? AND block=? AND workers=?',key)}
    t0=rows[0][1]
    releases=[(t-t0)*1000 for i,t,c in rows]
    calls=dispatch(releases,[c for i,t,c in rows],policy)
    inputs=[]
    kept=[]
    for (i,t,c),release,timing in zip(rows,releases,calls,strict=True):
        if timing is None:
            begin,end,state=None,None,'skipped'
        else:
            begin,end=timing
            state='late' if end-release>period else 'ontime'
            inputs.append((t,[exceptions.get((i,j),p) for j,p in enumerate(base[i],1)]))
            kept.append(i)
        db.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (*key,policy,i,release,c,begin,end,state))
    for mode in MODES:
        results={i:(decision,reason,candidates) for i,(_,candidates),(decision,reason,_) in
                 zip(kept,inputs,follow(inputs,mode),strict=True)}
        for i,t,c in rows:
            hit,reason,candidates=results.get(i,(None,'skipped',[]))
            rank=hit.rank if hit else None
            if policy=='fifo' and (rank,reason)!=expected[i,mode]:
                raise ValueError('archived scores do not reproduce the full-track decision')
            point=candidates[rank-1].coords() if hit else None
            outcome=check(known[i],point) if i in known else 'not_reviewed'
            db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)',
                       (*key,policy,i,mode,rank,reason,outcome))


def run(a,db,stop):
    db.executescript(DDL)
    with read(a.workers) as workers,read(a.peaks) as peaks,read(a.source) as src:
        parent={k:json.loads(v) for k,v in workers.execute('SELECT * FROM meta')}
        own=json.loads(db.execute("SELECT value FROM meta WHERE key='hashes'").fetchone()[0])
        if (parent['study']!='peak_workers_v1' or
             any(parent['hashes'][k]!=own[k] for k in ('peaks','source','peak_track','rear_match'))):
            raise ValueError('different experimental source')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('parent',json.dumps(parent)),
                 ('settings',json.dumps(dict(policies=POLICIES,budgets=PERIOD_MS,modes=MODES)))])
        for name,period in PERIOD_MS.items():
            known={i:tuple(xy) if status=='both' else None for i,status,*xy in src.execute(
                 "SELECT frame,review,x1,y1,x2,y2 FROM frames WHERE source=? AND review!='seed'",(name,))}
            base={i:[] for i, in peaks.execute('SELECT frame FROM exposures WHERE source=?',(name,))}
            for i,x,y,u,v,s,d in peaks.execute("""SELECT frame,x1,y1,x2,y2,score,spacing FROM candidates
                                      WHERE source=? ORDER BY frame,rank""",(name,)):
                base[i].append(Proposal(x,y,u,v,s,d))
            for b in range(6):
                stop()
                for w in (1,2,3):
                    for policy in POLICIES:
                        sequence(db,workers,name,b,w,period,known,base,policy)
                db.commit()
            print('Replayed',name,flush=True)
    if (db.execute('SELECT count(*) FROM events').fetchone()!=(829*18*3,) or
          db.execute('SELECT count(*) FROM decisions').fetchone()!=(829*18*3*len(MODES),)):
        raise ValueError('incomplete schedule')


def collect(db):
    for source,period in PERIOD_MS.items():
        for w in (1,2,3):
            for policy in POLICIES:
                key=source,w,policy
                rows=list(db.execute('''SELECT delivery,finish_ms-release_ms FROM events
                          WHERE source=? AND workers=? AND policy=?''',key))
                lag=[t for _,t in rows if t is not None]
                common=dict(source=source,workers=w,policy=policy,scheduled=len(rows),
                          skipped=len(rows)-len(lag),late=sum(t>period for t in lag),
                          p50_ms=quantile(lag,.5),p95_ms=quantile(lag,.95),max_ms=quantile(lag,1.))
                for mode in MODES:
                    values=list(db.execute('''SELECT delivery,result,rank FROM events JOIN decisions
                       USING(source,block,workers,policy,frame) WHERE source=? AND workers=?
                       AND policy=? AND mode=? AND result!='not_reviewed' ''',(*key,mode)))
                    known=[(d,r) for d,r,_ in values if r!='uncertain']
                    if len(known)!=6*19:
                        raise ValueError('incomplete reviews')
                    out=dict(**common,mode=mode,scorable=len(known),
                             uncertain=len(values)-len(known),
                             uncertain_issued=sum(r=='uncertain' and d=='ontime' and j is not None
                                                  for d,r,j in values))
                    out.update({d+'_'+r:sum((d,r)==pair for pair in known) for d in
                              ('ontime','late','skipped') for r in ('correct','wrong','withheld')})
                    yield out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('workers','peaks','source','output','csv'):
        p.add_argument(key,type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    a=p.parse_args()
    proof=a.csv.with_suffix('.local.json')
    if a.csv.exists() or proof.exists():
        p.error('new outputs required')
    files={k:getattr(a,k) for k in ('source','workers','peaks')}
    for k in ('cadence_study','peak_cadence','peak_track','peak_worker_report','rear_match',
              'anchor_comparison','refresh_summary','frozen_pairs'):
        files[k]=Path(__file__).with_name(k+'.py')
    create(a,'peak_cadence_v1',files,lambda db,stop:run(a,db,stop))
    with read(a.output) as db:
        write(a.csv,list(collect(db)))
    with proof.open('x') as f:
        json.dump(dict(version=1,utc=datetime.now(timezone.utc).isoformat(),source=digest(a.output),
                       csv=digest(a.csv),code=digest(Path(__file__))),f)


if __name__=='__main__':
    main()
