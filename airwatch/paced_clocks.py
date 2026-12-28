"""Hold optical selection and report histories fixed while changing the camera timestamp."""
import argparse
import csv
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import numpy as np

from .absolute_gap import estimate
from .analysis_store import encode
from .deadline_report import percentile
from .moving_audit import Q,px
from .paced_dispatch import MODES
from .persistent_trials import observations
from .reserve_protocol import digest

CLOCKS=('exposure','dispatch','completion')
POLICIES=('exact','wait100')
SHIFTS=(0,-40,40)
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(id INTEGER PRIMARY KEY,block INTEGER,view INTEGER,mode TEXT,seed_hex TEXT);
CREATE TABLE packets(run INTEGER REFERENCES runs,policy TEXT,draw INTEGER,packet INTEGER,tick INTEGER,
 snapshot_s REAL,exposure_s REAL,dispatch_s REAL,completion_s REAL,delivered INTEGER,
 status TEXT,along_residual_m REAL,forward_mps REAL,min_elapsed_s REAL,max_elapsed_s REAL,
 PRIMARY KEY(run,policy,draw,packet)) WITHOUT ROWID;
CREATE TABLE results(run INTEGER REFERENCES runs,policy TEXT,clock TEXT,draw INTEGER,shift_m INTEGER,
 lower_m REAL,upper_m REAL,final TEXT,first TEXT,first_s REAL,first_direction_s REAL,
 first_direction TEXT,PRIMARY KEY(run,policy,clock,draw,shift_m)) WITHOUT ROWID;
"""


def timestamps(q,dispatch,finish):
    target=Q[q]
    a,b=dispatch[q],finish[q]
    if (np.isinf(a).any() or np.isinf(b).any() or (np.isnan(a)!=np.isnan(b)).any()
            or (a<target-1.e-8).any() or (b<a).any()):
        raise ValueError('invalid paced camera times')
    return dict(exposure=np.zeros_like(target),dispatch=a-target,completion=b-target)


def windows(t,use,v,delta,low,high,delivery):
    """Check all late prefixes. A report and the camera output must both have arrived."""
    if (t.shape!=delivery.shape or t.shape[1]!=10
            or np.any(use&(~np.isfinite(delivery)|(delivery<t)))):
        raise ValueError('invalid paired time')
    latest=np.maximum.accumulate(np.where(use,delivery,-np.inf),axis=1)
    if np.any(use&(delivery<latest)):
        raise ValueError('out of order processing')
    spans=[]
    for end in (8,9,10):
        spans.append(estimate(delta,v,t,use&(np.arange(10)<end),low,high).late)
    return spans,latest[:,7:]-t[:,5,None]


def evaluate(spans,elapsed,bad,shift):
    """Retain initial decisions separately from the final result. Zero may be unresolved."""
    values=np.full((len(bad),3),'missing',dtype='U12')
    for j,e in enumerate(spans):
        for label,mask in e.classify(shift).items():
            values[mask,j]=label
        values[bad&e.eligible,j]='unsupported'
    done=spans[-1]
    for i in range(len(bad)):
        if not done.eligible[i] or bad[i]:
            yield i,shift,None,None,str(values[i,-1]),None,None,None,None
            continue
        first=next(j for j in range(3) if spans[j].eligible[i])
        direction=next((j for j in range(3) if values[i,j] in ('ahead','behind')),None)
        yield (i,shift,float(done.lower[i]+shift),float(done.upper[i]+shift),
               str(values[i,-1]),str(values[i,first]),float(elapsed[i,first]),
               None if direction is None else float(elapsed[i,direction]),
               None if direction is None else str(values[i,direction]))


def checked(rows,baseline,shift):
    k={0:0,-40:1,40:2}[shift]
    for r,b in zip(rows,baseline,strict=True):
        if r[0]!=b[0] or r[4]!=b[3+k] or (r[2] is None)!=(b[1] is None):
            raise ValueError('source comparison changed')
        if r[2] is not None and max(abs(r[i+1]-shift-b[i]) for i in (1,2))>1.e-6:
            raise ValueError('source interval changed')


def transfer(source,out,run,shot,actor,policy):
    axis=px.pair.basis()[0]
    _,start,target,point,_=px.reference(shot)
    if target!=actor or abs(np.linalg.norm(axis)-1.)>1.e-9:
        raise ValueError('wrong subject or axis')
    def pos(t):
        return point(t+start)
    data=list(source.execute("""SELECT tick,target_s,source_tick,reason,along_m,speed_mps,
        dispatch_s,q.completion_s FROM queries q LEFT JOIN frames f
        ON f.run=q.run AND f.slot=45+3*q.tick
        WHERE q.run=? AND policy=? ORDER BY tick""",(run,policy)))
    if [r[:2] for r in data]!=list(enumerate(Q)) or any(r[2] not in (None,r[0]) for r in data):
        raise ValueError('expected exact exposures')
    # Undo the stored signed error representation. Only along-axis components
    # enter the comparison. Each reconstructed exposure decision is checked.
    errors=np.asarray([r[4:6] for r in data],float)
    state=np.stack([pos(Q),(pos(Q+.05)-pos(Q-.05))/.1],axis=1)+errors[:,:,None]*axis
    bad=np.asarray([r[3]=='unsupported' for r in data])
    t,use,v,delta,_,clocks,wrong,_=observations((state,bad,None),actor,pos,axis)
    low,high=clocks['paired']
    _,q,kept,*_=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    dispatch,finish=np.asarray([r[6:] if r[2] is not None else (None,None) for r in data],float).T
    offsets=timestamps(q,dispatch,finish)
    if np.any(use&~np.isfinite(finish[q])):
        raise ValueError('unavailable exposure')
    delivered=np.maximum(t,finish[q])
    def packets():
        def number(x):
            return float(x) if np.isfinite(x) else None
        for i,j in np.ndindex(t.shape):
            k=int(q[i,j])
            reason=('dropped' if not kept[i,j] else data[k][3] if data[k][3]!='supported'
                    else 'slow' if not use[i,j] else 'usable')
            yield (run,policy,i,j,k,float(t[i,j]),float(Q[k]),number(dispatch[k]),number(finish[k]),
                   int(kept[i,j]),reason,number(delta[i,j]),number(v[i,j]),float(low[i,j]),float(high[i,j]))
    out.executemany('INSERT INTO packets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',packets())
    ref=list(source.execute("""SELECT draw,lower_m,upper_m,control,minus40,plus40
        FROM comparisons WHERE run=? AND policy=? ORDER BY draw""",(run,policy)))
    for clock,offset in offsets.items():
        estimates,elapsed=windows(t,use,v,delta,low+offset,high+offset,delivered)
        for shift in SHIFTS:
            rows=list(evaluate(estimates,elapsed,wrong,shift))
            if clock=='exposure':
                checked(rows,ref,shift)
            out.executemany('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                            ((run,policy,clock,*r) for r in rows))

def summarize(db):
    db.row_factory=sqlite3.Row
    for mode in MODES:
        for policy in POLICIES:
            for clock in CLOCKS:
                for shift in SHIFTS:
                    target={0:'inside',-40:'behind',40:'ahead'}[shift]
                    rows=list(db.execute("""SELECT a.*,b.final AS baseline FROM results a
                       JOIN runs r ON a.run=r.id JOIN results b USING(run,policy,draw,shift_m)
                       WHERE r.mode=? AND a.policy=? AND a.clock=? AND b.clock='exposure'
                       AND a.shift_m=?""",(mode,policy,clock,shift)))
                    if len(rows)!=3072:
                        raise ValueError('incomplete group')
                    use=[r for r in rows if r['first_s'] is not None]
                    def wrong(d):
                        return d in ('ahead','behind') and d!=target
                    hits=sum(r['final']==target for r in use)
                    first=[r['first_s'] for r in use]
                    errors=[abs((r['upper_m']+r['lower_m'])/2.-shift) for r in use]
                    good=[r['first_direction_s'] for r in use if r['first_direction']==target]
                    yield dict(mode=mode,policy=policy,clock=clock,shift_m=shift,
                        draws=len(rows),usable=len(use),missing=sum(r['final']=='missing' for r in rows),
                        unsupported=sum(r['final']=='unsupported' for r in rows),
                        first_target=sum(r['first']==target for r in use),final_target=hits,
                        gained=sum(r['final']==target and r['baseline']!=target for r in use),
                        lost=sum(r['final']!=target and r['baseline']==target for r in use),
                        wrong_final=sum(wrong(r['final']) for r in use),
                        wrong_first_direction=sum(wrong(r['first_direction']) for r in use),
                        wrong_runs=len({r['run'] for r in use if wrong(r['final'])}),
                        midpoint_abs_m_p50=percentile(errors,50),midpoint_abs_m_p95=percentile(errors,95),
                        eligible_s_p50=percentile(first,50),eligible_s_p95=percentile(first,95),
                        right_direction_by3s=sum(s<=3. for s in good) if shift else None,
                        right_direction_by5s=sum(s<=5. for s in good) if shift else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('summary',type=Path)
    p.add_argument('--stop-dir',action='append',type=Path,default=[])
    p.add_argument('--until',type=datetime.fromisoformat)
    a=p.parse_args()
    if (a.output.exists() or a.summary.exists() or a.output.suffix!='.sqlite' or a.summary.suffix!='.csv'
            or a.until and a.until.tzinfo is None):
        p.error('use new SQLite and CSV files and a UTC offset for any deadline')
    def stop():
        if (any((d/'STOP').exists() for d in [a.output.parent,*a.stop_dir])
                or a.until and datetime.now(timezone.utc)>=a.until):
            raise InterruptedError('stopped')
    stop()
    with TemporaryDirectory(dir=a.output.parent) as tmp:
        stage=Path(tmp)/'clock.sqlite'
        source=sqlite3.connect(a.source.resolve().as_uri()+'?mode=ro',uri=True)
        out=sqlite3.connect(stage)
        try:
            out.executescript('PRAGMA foreign_keys=ON;PRAGMA user_version=1;'+DDL)
            ref={k:json.loads(v) for k,v in source.execute('SELECT * FROM metadata')}
            if ref['study']!='paced_results_v1':
                raise ValueError('wrong source')
            meta=dict(protocol='paced_clocks_v1',source_sha256=digest(a.source),
                      created_utc=datetime.now(timezone.utc).isoformat(),metadata=ref,
                      implementation=digest(Path(__file__)))
            out.executemany('INSERT INTO metadata VALUES (?,?)',[(k,encode(v)) for k,v in meta.items()])
            for run,block,view,mode,seed,shot,actor in source.execute(
                    'SELECT id,block,view,mode,seed_hex,config,aircraft FROM runs ORDER BY id'):
                stop()
                out.execute('INSERT INTO runs VALUES (?,?,?,?,?)',(run,block,view,mode,seed))
                for policy in POLICIES:
                    transfer(source,out,run,shot,actor,policy)
            stop()
            if (out.execute('PRAGMA foreign_key_check').fetchone() or
                    out.execute('SELECT count(*) FROM packets').fetchone()[0]!=36*2*256*10 or
                    digest(a.source)!=meta['source_sha256']):
                raise ValueError('source changed or outputs incomplete')
            out.commit()
            out.execute('CREATE INDEX policy_idx ON results(policy,clock,shift_m)')
            rows=list(summarize(out))
            out.commit()
        finally:
            out.close()
            source.close()
        stop()
        if a.output.exists():
            raise FileExistsError(a.output)
        stage.rename(a.output)
    with a.summary.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Checked exposure controls and released',len(rows),'groups')


if __name__=='__main__':
    main()
